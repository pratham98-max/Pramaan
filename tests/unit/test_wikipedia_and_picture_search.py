"""What Wikipedia says about an unchecked claim, and fact-checks found by the picture itself."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from apps.api.evidence.live_lookup import lookup_factchecks_by_picture
from apps.api.evidence.retrieve import EvidenceCandidate
from apps.api.evidence.wikipedia import WikipediaUnavailableError, look_up
from apps.api.llm.mm_verifier import verify_with_mm_llm
from apps.api.routers import verify
from tests.unit import test_picture_only as pictures
from tests.unit import test_verification_state as base

api = base.api  # the real app without models or network
_Api = base._Api

CLAIM = "Chandrayaan-3 landed on the Moon"
LANDED = "Chandrayaan-3 touched down on the Moon on 23 August 2023."
PAGES = [
    {
        "index": 2,
        "title": "Chandrayaan-2",
        "extract": "Chandrayaan-2 landed hard on the Moon and its lander was lost.",
        "revisions": [{"revid": 2, "timestamp": "2026-01-01T00:00:00Z"}],
    },
    {
        "index": 1,
        "title": "Chandrayaan-3",
        "extract": f"Chandrayaan-3 is a mission of ISRO.\n{LANDED} It was a first for India.",
        "revisions": [{"revid": 77, "timestamp": "2026-12-29T10:00:00Z"}],
    },
]
PICTURE = "https://cdn.example.com/p.jpg?sig=1"
_RATED = EvidenceCandidate(
    doc_id="f0",
    title="A flood",
    url="https://www.boomlive.in/f0",
    publisher="BOOM",
    date="2024-01-01",
    snippet="Flood",
    similarity=0.9,
    source_type="factcheck_api",
    verdict_hint="False",
    by_meaning=True,
)


def _wikipedia(pages: list[dict[str, Any]], status: int = 200) -> httpx.MockTransport:
    return httpx.MockTransport(
        lambda _: httpx.Response(status, json={"query": {"pages": pages}} if pages else {})
    )


async def _never(_: str, __: list[str]) -> tuple[int, str]:
    raise AssertionError("asked about nothing")


@pytest.mark.asyncio
async def test_the_sentence_is_copied_from_an_article_about_the_claim() -> None:
    offered: list[str] = []

    async def pick(_: str, sentences: list[str]) -> tuple[int, str]:
        offered.extend(sentences)
        return sentences.index(LANDED), "अनुवाद"

    found = await look_up(CLAIM, pick, transport=_wikipedia(PAGES))
    assert found is not None and (found.sentence, found.translation) == (LANDED, "अनुवाद")
    assert (found.title, found.date) == ("Chandrayaan-3", "2026-12-29")
    assert found.url == "https://en.wikipedia.org/w/index.php?title=Chandrayaan-3&oldid=77"
    assert not any("Chandrayaan-2" in sentence for sentence in offered)  # another mission


@pytest.mark.asyncio
async def test_nothing_is_shown_without_a_fitting_article_or_sentence() -> None:
    async def nothing_fits(_: str, __: list[str]) -> None:
        return None

    listed = PAGES[1] | {"pageprops": {"disambiguation": ""}}
    assert await look_up(CLAIM, nothing_fits, transport=_wikipedia(PAGES)) is None
    for pages in ([], [PAGES[0]], [listed]):
        assert await look_up(CLAIM, _never, transport=_wikipedia(pages)) is None


@pytest.mark.asyncio
async def test_a_busy_wikipedia_is_not_nothing_found(monkeypatch: pytest.MonkeyPatch) -> None:
    async def no_wait(_: float) -> None:
        return None

    monkeypatch.setattr("apps.api.evidence.wikipedia.asyncio.sleep", no_wait)
    busy = httpx.MockTransport(lambda _: httpx.Response(200, json={"error": {"code": "busy"}}))
    with pytest.raises(WikipediaUnavailableError):
        await look_up(CLAIM, _never, transport=busy)


def _gemini(**answer: Any) -> httpx.MockTransport:
    text = json.dumps({"effect": "confirms", "number": 1} | answer)
    body = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
    return httpx.MockTransport(lambda _: httpx.Response(200, json=body))


@pytest.fixture
def unrated(api: _Api, monkeypatch: pytest.MonkeyPatch) -> _Api:
    """The app with the AI switched on, for a claim that no fact-checker rated."""
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    monkeypatch.setattr(verify, "mm_llm_enabled", lambda: True)
    monkeypatch.setattr("apps.api.llm.mm_verifier._key", lambda _: "dummy")
    monkeypatch.setattr(api.state.settings, "use_mm_llm", True)
    pictures._judges(monkeypatch)
    api.state.factcheck_transport = httpx.MockTransport(lambda _: httpx.Response(200, json={}))
    api.state.wikipedia_transport = _wikipedia([PAGES[1]])
    api.state.gemini_transport = _gemini()
    return api


def _spy(asked: list[str], real: Any) -> Any:
    async def spy(claim: str, *args: Any, **kwargs: Any) -> Any:
        asked.append(claim)
        return await real(claim, *args, **kwargs)

    return spy


async def _post(api: _Api, text: str = CLAIM, **form: str) -> dict[str, Any]:
    reply = await api.client.post("/v1/verify", data={"text": text, **form})
    body: dict[str, Any] = reply.json()
    return body


@pytest.mark.asyncio
async def test_wikipedia_is_shown_but_never_scored(unrated: _Api) -> None:
    told = await _post(unrated)
    assert told["wikipedia"]["title"] == "Chandrayaan-3"
    assert told["wikipedia"]["sentence"] in PAGES[1]["extract"]
    assert told["wikipedia"]["translation"] == ""  # an English reader needs none

    unrated.state.verify_cache.clear()
    unrated.state.wikipedia_transport = _wikipedia([])
    silent = await _post(unrated)
    assert silent["wikipedia"] is None
    for field in ("score", "band", "insufficient_evidence", "reasons", "evidence"):
        assert told[field] == silent[field]


@pytest.mark.asyncio
@pytest.mark.parametrize("answer", [{"effect": "neither"}, {"number": 0}, {"number": 99}])
async def test_an_unsure_ai_shows_no_sentence(unrated: _Api, answer: dict[str, Any]) -> None:
    unrated.state.gemini_transport = _gemini(**answer)
    assert (await _post(unrated))["wikipedia"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("translated", [True, False])
async def test_the_translation_is_asked_for_as_plain_text(unrated: _Api, translated: bool) -> None:
    # Inside JSON the AI wrote some Hindi and Tamil as \u codes, and then misspelled them.
    def reply(request: httpx.Request) -> httpx.Response:
        asked = json.loads(request.content)
        text = json.dumps({"effect": "confirms", "number": 1})
        if asked["generationConfig"]["responseMimeType"] == "text/plain":
            assert "into Tamil" in asked["contents"][0]["parts"][0]["text"]
            if not translated:
                return httpx.Response(400)
            text = "தமிழ்\n"
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    unrated.state.gemini_transport = httpx.MockTransport(reply)
    body = await _post(unrated, meta=json.dumps({"ui_lang": "ta"}))
    note = body["wikipedia"]
    assert (note["translation"], note["lang"]) == ("தமிழ்" if translated else "", "ta")
    assert note["sentence"]
    assert (
        len(unrated.state.verify_cache._store) == translated
    )  # asked again when translating failed


@pytest.mark.asyncio
async def test_a_slow_translation_does_not_lose_the_sentence(
    unrated: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def reply(request: httpx.Request) -> httpx.Response:
        if json.loads(request.content)["generationConfig"]["responseMimeType"] == "text/plain":
            await asyncio.sleep(30)
        text = json.dumps({"effect": "confirms", "number": 1})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    monkeypatch.setattr(verify, "WIKIPEDIA_SECONDS", 1.5)
    unrated.state.gemini_transport = httpx.MockTransport(reply)
    note = (await _post(unrated, meta=json.dumps({"ui_lang": "ta"})))["wikipedia"]
    assert note["sentence"] and note["translation"] == ""


@pytest.mark.asyncio
async def test_a_wikipedia_outage_is_not_kept_for_a_day(unrated: _Api) -> None:
    unrated.state.wikipedia_transport = _wikipedia([], status=503)
    down = await _post(unrated)
    assert down["wikipedia"] is None and down["band"] == "uncertain"
    unrated.state.wikipedia_transport = _wikipedia([PAGES[1]])
    assert (await _post(unrated))["wikipedia"] is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("why", ["AI failed", "Groq answered", "only a Groq key", "no time left"])
async def test_wikipedia_is_not_asked_when_no_sentence_can_come_back(
    unrated: _Api, monkeypatch: pytest.MonkeyPatch, why: str
) -> None:
    async def judge(_: str, evidence: list[Any], **__: Any) -> Any:
        if why == "AI failed":
            return None
        groq = unrated.state.settings.models_config["llm"]["backup_model"]
        model = groq if "Groq" in why else "gemini"
        return base._says_same_claim(evidence, True).model_copy(update={"answered_by": model})

    def refuse(_: httpx.Request) -> httpx.Response:
        raise AssertionError("Wikipedia was asked")

    monkeypatch.setattr(verify, "verify_with_mm_llm", judge)
    unrated.state.wikipedia_transport = httpx.MockTransport(refuse)
    if why == "only a Groq key":
        keys = {"GROQ_API_KEY": "dummy"}
        monkeypatch.setattr("apps.api.llm.mm_verifier._key", lambda name: keys.get(name, ""))
    if why == "no time left":
        monkeypatch.setattr(verify, "ANSWER_BY_SECONDS", 0.0)
    asked: list[str] = []
    monkeypatch.setattr(verify, "look_up", _spy(asked, verify.look_up))
    body = await _post(unrated)
    assert body["wikipedia"] is None and asked == []
    assert len(unrated.state.verify_cache._store) == (why == "only a Groq key")


@pytest.mark.asyncio
async def test_a_rated_post_does_not_ask_wikipedia(unrated: _Api) -> None:
    unrated.state.factcheck_transport = httpx.MockTransport(lambda _: base.FOUND)
    body = await _post(unrated, text=base.POST)
    assert body["band"] == "likely_false" and body["wikipedia"] is None


def _google(asked: list[httpx.Request], status: int = 200) -> httpx.MockTransport:
    """Google finds nothing by words, and one fact-check by the picture."""
    review = {"url": "https://www.boomlive.in/x", "title": "Old video", "textualRating": "False"}
    claim = {"text": "Video shows a flood in Assam", "claimReview": [review]}

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        if request.url.path.endswith("claims:imageSearch"):
            return httpx.Response(status, json={"results": [{"claim": claim}]})
        return httpx.Response(200, json={})

    return httpx.MockTransport(answer)


def _by_picture(asked: list[httpx.Request]) -> list[str]:
    return [r.url.params["imageUri"] for r in asked if "imageUri" in r.url.params]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("same", "band", "stance"),
    [(True, "likely_false", "contradicts"), (False, "uncertain", "related")],
)
async def test_a_fact_check_found_by_the_picture_counts_only_if_the_ai_agrees(
    api: _Api, monkeypatch: pytest.MonkeyPatch, same: bool, band: str, stance: str
) -> None:
    asked: list[httpx.Request] = []
    api.state.factcheck_transport = _google(asked)

    async def judged(_: str, evidence: list[Any], **__: Any) -> Any:
        return base._says_same_claim(evidence, same)

    monkeypatch.setattr(verify, "verify_with_mm_llm", judged)
    body = await _post(api, text="Heavy rain in Chennai today", image_url=PICTURE)
    assert _by_picture(asked) == [PICTURE]
    assert body["band"] == band
    assert [e["stance"] for e in body["evidence"]] == [stance]


@pytest.mark.asyncio
async def test_without_the_ai_a_picture_match_decides_nothing(api: _Api) -> None:
    api.state.factcheck_transport = _google([])
    body = await _post(api, text="Heavy rain in Chennai today", image_url=PICTURE)
    assert body["band"] == "uncertain"
    assert [e["stance"] for e in body["evidence"]] == ["related"]


@pytest.mark.asyncio
async def test_a_picture_without_words_still_finds_its_fact_check(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    pictures._reads(monkeypatch, "")
    api.state.factcheck_transport = _google([])
    files = {"image": ("a.jpg", pictures._photo(), "image/jpeg")}
    reply = await api.client.post("/v1/verify", data={"image_url": PICTURE}, files=files)
    body = reply.json()
    assert [e["stance"] for e in body["evidence"]] == ["related"] and body["band"] == "uncertain"
    assert body["branches"]["retrieval"]["status"] == "ok"
    assert {"no_text_in_image", "related_factchecks"} <= {r["id"] for r in body["reasons"]}


@pytest.mark.asyncio
async def test_a_failed_search_is_told_also_for_a_picture_without_words(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    pictures._reads(monkeypatch, "")
    api.state.factcheck_transport = _google([], 503)
    files = {"image": ("a.jpg", pictures._photo(), "image/jpeg")}
    reply = await api.client.post("/v1/verify", data={"image_url": PICTURE}, files=files)
    body = reply.json()
    assert {"no_text_in_image", "search_unavailable"} <= {r["id"] for r in body["reasons"]}
    assert body["branches"]["retrieval"]["status"] == "unavailable"


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [404, 503])
async def test_a_failed_picture_search_is_told_and_not_kept(api: _Api, status: int) -> None:
    # 404: Google cannot load this picture, now or later. Anything else is an outage.
    api.state.factcheck_transport = _google([], status)
    body = await _post(api, text="Heavy rain in Chennai today", image_url=PICTURE)
    outage = status == 503
    assert ("search_unavailable" in {r["id"] for r in body["reasons"]}) == outage
    assert len(api.state.verify_cache._store) == (not outage)


@pytest.mark.asyncio
async def test_a_fact_check_of_the_picture_is_not_crowded_out(api: _Api) -> None:
    def near(claim: str, top_k: int = 4) -> list[EvidenceCandidate]:
        return [
            replace(_RATED, doc_id=f"f{n}", url=f"https://www.boomlive.in/f{n}") for n in range(6)
        ]

    api.state.feed_retriever = SimpleNamespace(retrieve=near)
    api.state.factcheck_transport = _google([])
    body = await _post(api, text="Heavy rain in Chennai today", image_url=PICTURE)
    assert "https://www.boomlive.in/x" in [e["url"] for e in body["evidence"]]


@pytest.mark.asyncio
async def test_a_rating_nobody_judged_makes_the_check_incomplete(
    api: _Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def says_nothing_about_ratings(_: str, evidence: list[Any], **__: Any) -> Any:
        answer = base._says_same_claim(evidence, True)
        return answer.model_copy(update={"fact_checks": []})  # as when Groq answers

    monkeypatch.setattr(verify, "verify_with_mm_llm", says_nothing_about_ratings)
    api.state.factcheck_transport = _google([])
    body = await _post(api, text="Heavy rain in Chennai today", image_url=PICTURE)
    assert "ai_check_unavailable" in {r["id"] for r in body["reasons"]}


@pytest.mark.asyncio
async def test_a_much_used_picture_leaves_room_for_other_sources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_FACTCHECK_API_KEY", "dummy")

    def many(_: httpx.Request) -> httpx.Response:
        reviews = [{"url": f"https://www.boomlive.in/{n}", "title": "Old"} for n in range(6)]
        claims = [{"claim": {"text": "A flood", "claimReview": [r]}} for r in reviews]
        return httpx.Response(200, json={"results": claims})

    found = await lookup_factchecks_by_picture(PICTURE, transport=httpx.MockTransport(many))
    assert len(found) == 3


@pytest.mark.asyncio
async def test_gemini_cannot_leave_out_a_rating() -> None:
    """It did in 1 of 6 checks of the Hindi demo poster, which then read "uncertain"."""
    sent: list[dict[str, Any]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content)["generationConfig"]["responseSchema"])
        return httpx.Response(400)  # not asked again

    news = replace(_RATED, doc_id="n1", verdict_hint=None)
    for evidence, picture in (([_RATED, news], None), ([news], b"x"), ([], None)):
        await verify_with_mm_llm(
            "x",
            evidence,
            image_bytes=picture,
            use_mm_llm=True,
            api_key="k",
            groq_api_key="",
            transport=httpx.MockTransport(answer),
        )
    ratings = sent[0]["properties"]["fact_checks"]
    assert ratings["minItems"] == 1 and "fact_checks" in sent[0]["required"]
    assert ratings["items"]["properties"]["doc_id"]["enum"] == ["f0"]  # not the news report
    assert all("fact_checks" not in shape["properties"] for shape in sent[1:])
    # An answer about a picture that says nothing about the picture would be thrown away.
    about_picture = [shape["properties"]["image_matches_caption"]["nullable"] for shape in sent]
    assert about_picture == [True, False, True]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "http://10.0.0.5/a.jpg",
        "http://localhost/a.jpg",
        "data:image/png;x",
        "https://user:secret@8.8.8.8/a.jpg",
    ],
)
async def test_a_private_address_is_never_sent_to_google(api: _Api, url: str) -> None:
    asked: list[httpx.Request] = []
    api.state.factcheck_transport = _google(asked)
    api.state.require_public_dns = True
    await _post(api, text="Heavy rain in Chennai today", image_url=url)
    assert _by_picture(asked) == []
