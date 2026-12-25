"""Three ways a post got a wrong verdict (docs/decisions/system-audit-2026-12-25.md)."""

from __future__ import annotations

import json

import httpx
import pytest

from apps.api.evidence.live_lookup import _drop_loose_ratings
from apps.api.evidence.retrieve import EvidenceCandidate
from apps.api.evidence.stance import content_tokens, post_negates
from apps.api.llm.mm_verifier import verify_with_mm_llm


@pytest.mark.parametrize(
    ("post", "checked"),
    [
        # Ram temple opened in Ayodhya / Hindu temple torn down in Kerala
        ("अयोध्या में राम मंदिर का उद्घाटन किया गया", "केरल में हिंदू मंदिर को ध्वस्त किया गया"),
        # Metro opened in Pune / school closed in Nagpur
        ("पुण्यात मेट्रो सुरू करण्यात आली आहे", "नागपूरमध्ये शाळा बंद करण्यात आली आहे"),
        # "A video of ... is being shared on social media": flood in Chennai / tiger in Madurai
        (
            "சென்னை வெள்ளம் என்று சமூக ஊடகங்களில் ஒரு வீடியோ பகிரப்பட்டு வருகிறது",
            "மதுரை புலி என்று சமூக ஊடகங்களில் ஒரு வீடியோ பகிரப்பட்டு வருகிறது",
        ),
        # A bridge built in Kolkata / school closed in Dhaka
        ("কলকাতায় একটি সেতু তৈরি করা হয়েছে", "ঢাকায় একটি স্কুল বন্ধ করা হয়েছে"),
    ],
)
def test_grammar_words_do_not_make_two_claims_the_same(post: str, checked: str) -> None:
    hit = EvidenceCandidate(
        doc_id="d",
        title="t",
        url="https://www.boomlive.in/x",
        publisher="BOOM",
        date="2024-01-01",
        snippet=checked,
        similarity=0.8,
        source_type="factcheck_api",
        verdict_hint="False",
    )
    assert _drop_loose_ratings(post, [hit])[0].verdict_hint is None
    assert _drop_loose_ratings(checked, [hit])[0].verdict_hint == "False"


@pytest.mark.parametrize(
    ("denial", "claim"),
    [
        ("প্রধানমন্ত্রী নরেন্দ্র মোদী পদত্যাগ করেননি", "প্রধানমন্ত্রী নরেন্দ্র মোদী পদত্যাগ করেছেন"),
        ("কলকাতায় স্কুল বন্ধ করা হয়নি", "কলকাতায় স্কুল বন্ধ করা হয়েছে"),
        ("কলকাতায় স্কুল বন্ধ করা হয় নি", "কলকাতায় স্কুল বন্ধ করা হয়েছে"),
        ("টিকায় মাইক্রোচিপ নেই", "টিকায় মাইক্রোচিপ আছে"),
        ("पुण्यातील शाळा बंद नाहीत", "पुण्यातील शाळा बंद आहेत"),
        ("मोदी पुण्यात सभेला आले नव्हते", "मोदी पुण्यात सभेला आले होते"),
        ("लसीमध्ये मायक्रोचिप नसल्याचे स्पष्ट", "लसीमध्ये मायक्रोचिप असल्याचे स्पष्ट"),
        ("मोदी ने इस्तीफा नही दिया", "मोदी ने इस्तीफा दिया"),
        ("முதல்வர் ராஜினாமா செய்யவில்லை", "முதல்வர் ராஜினாமா செய்தார்"),
    ],
)
def test_a_denial_does_not_get_the_rating_of_the_claim_it_denies(denial: str, claim: str) -> None:
    assert post_negates(denial, claim)
    assert not post_negates(denial, denial)


@pytest.mark.parametrize(
    "text",
    [
        "কোম্পানি পাকিস্তানি পানি আমদানি শুরু করেছে",  # nouns in -ni: company, Pakistani, water
        "তিনি ফেনি থেকে ধোনি দেখতে গেছেন",  # he, the town of Feni, Dhoni
        "नये साल पर मोदी ने मत दिया",  # Hindi: new year, vote ("नये" is "must not" in Marathi)
        "नसीम ने नसरीन को फोन किया",  # names
        "ইয়েমেনি নাগরিক খামেনি ও খোমেনি",  # Yemeni, Khamenei, Khomeini
        "लिंबू पाण्याने कर्करोग नाहीसा होतो",  # "disappears"
        "தில்லை நடராஜர் கோவில் வில்லை",  # the Thillai temple, "tablet"
        "இந்திய எல்லை அருகே நெல்லை மாணவர்",  # border, a town
    ],
)
def test_words_that_only_look_like_denials(text: str) -> None:
    assert not post_negates(text, "Modi resigned today")


def test_a_denial_in_another_sentence_is_not_about_the_claim() -> None:
    # "This video shows Ram Navami in Pakistan. The media will not show it." One word is shared.
    post = "पाकिस्तान में मनाई गई रामनवमी का है ये वीडियो। मीडिया यह नहीं दिखाएगा।"
    checked = "ये वीडियो पाकिस्तान में राम नवमी के अवसर पर निकाली गयी झांकी का है।"
    assert not post_negates(post, checked)


def test_words_are_compared_in_one_spelling() -> None:
    joiner = "\u200d"
    assert content_tokens(f"तस्{joiner}वीर अयोध्या") == content_tokens("अयोध्या")
    assert content_tokens("केले में वायरस") == {"केले", "वायरस"}  # banana, not Marathi "did"
    assert post_negates(f"मोदी पुण्यात आले नव्{joiner}हते", "मोदी पुण्यात आले होते")


@pytest.mark.asyncio
async def test_the_ai_cannot_judge_an_image_that_was_not_sent() -> None:
    answer = {
        "claim": "Flood in Assam",
        "supported": "insufficient",
        "confidence": 0.5,
        "rationale": "No evidence.",
        "image_assessment": "ai_generated",
        "image_finding": "Looks generated.",
        "image_matches_caption": False,
        "caption_finding": "Shows something else.",
    }
    body = {"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]}
    out = await verify_with_mm_llm(
        "Look at this AI-generated picture of the flood in Assam",
        [],
        use_mm_llm=True,
        api_key="k",
        groq_api_key="",
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, json=body)),
    )
    assert out is not None
    assert (out.image_assessment, out.image_finding) == ("none", None)
    assert (out.image_matches_caption, out.caption_finding) == (None, None)
