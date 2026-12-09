"""Unit tests for Phase 5 retrieval, evidence engine, link checking, and MM-LLM verifier."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from apps.api.evidence.claim_extract import extract_claims
from apps.api.evidence.link_check import (
    get_allowlisted_domains,
    is_allowlisted_url,
    strip_tracking_params,
    validate_evidence_url,
)
from apps.api.evidence.live_lookup import (
    build_boolean_news_query,
    build_search_keywords,
    dedupe_candidates,
    lookup_allowlisted_news,
    lookup_allowlisted_rss,
    lookup_google_factcheck,
)
from apps.api.evidence.retrieve import EvidenceCandidate, LocalCorpusRetriever
from apps.api.evidence.stance import LexicalStanceClassifier
from apps.api.llm.mm_verifier import (
    detect_classifier_disagreement,
    verify_with_mm_llm,
)
from retrieval.build_corpus import build_corpus_from_jsonl, write_corpus_jsonl
from retrieval.build_index import VectorIndex, build_index_from_corpus
from retrieval.embed import HashingDenseEmbedder
from retrieval.eval_retrieval import RetrievalQuery, evaluate_retrieval


def test_corpus_index_and_recall_at_k(tmp_path: Path) -> None:
    raw_file = tmp_path / "factchecks.jsonl"
    rows = [
        {
            "url": "https://www.boomlive.in/fact-check/pune-flood-old",
            "source": "BOOM Live",
            "lang": "mr",
            "title": "Old Chennai flood video shared as Pune today",
            "text": "पुणे येथील व्हायरल पूर व्हिडिओ जुना असून २०२१ मधील चेन्नईचा आहे.",
            "published_at": "2024-07-18",
            "label": "misleading",
        },
        {
            "url": "https://www.thehindu.com/news/metro-schedule-2026",
            "source": "The Hindu",
            "lang": "en",
            "title": "Metro authority announces Sunday schedule",
            "text": "Official metro rail press release confirms Sunday commuter train timings.",
            "published_at": "2026-11-28",
            "label": "credible",
        },
    ]
    raw_file.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8"
    )

    docs = build_corpus_from_jsonl([raw_file], allowlist_domains=get_allowlisted_domains())
    assert len(docs) == 2

    corpus_path = tmp_path / "corpus.jsonl"
    write_corpus_jsonl(corpus_path, docs)

    embedder = HashingDenseEmbedder()
    index_dir = tmp_path / "index"
    build_index_from_corpus(corpus_path, index_dir, embedder=embedder)

    loaded = VectorIndex.load(index_dir)
    retriever = LocalCorpusRetriever(loaded, embedder)
    hits = retriever.retrieve("पुणे पूर व्हिडिओ चेन्नई", top_k=2)
    assert len(hits) == 2
    assert hits[0].publisher == "BOOM Live"

    queries = [
        RetrievalQuery(
            query_id="q1",
            claim="पुणे पूर व्हिडिओ चेन्नई",
            relevant_doc_ids={docs[0].doc_id},
            lang="mr",
        ),
        RetrievalQuery(
            query_id="q2",
            claim="Metro Sunday commuter train timings",
            relevant_doc_ids={docs[1].doc_id},
            lang="en",
        ),
    ]
    eval_res = evaluate_retrieval(queries, loaded, embedder)
    assert eval_res["recall@1"] == 1.0
    assert eval_res["recall@5"] == 1.0


def test_claim_extract_and_stance() -> None:
    claims = extract_claims("Hello friends. Pune metro announced 2026 timetable today! Share fast.")
    assert len(claims) >= 1
    assert "2026" in claims[0]

    stance = LexicalStanceClassifier()
    assert (
        stance.classify(
            "Pune bridge collapsed today",
            "Old 2018 bridge video shared as fake claim",
            verdict_hint="False",
        )
        == "contradicts"
    )
    assert (
        stance.classify(
            "Metro timetable confirmed for Sunday",
            "Official press release confirmed Sunday metro timetable",
        )
        == "supports"
    )
    assert (
        stance.classify(
            "India launches satellite Sriharikota spaceport today",
            "Video shows fake riot in India today",
            verdict_hint="False",
        )
        == "unrelated"
    )
    assert (
        stance.classify(
            "How a man fatal fall at a fort in India sparked a trial by media",
            (
                "Scripted video falsely viral as distressed father confronting spoilt "
                "daughter in Bihar making rounds on social media involving a young man."
            ),
            verdict_hint="false",
        )
        == "unrelated"
    )
    assert (
        stance.classify(
            "Reserve Bank keeps repo rate steady at meeting",
            "Reserve Bank keeps policy repo rate unchanged after monetary policy meeting",
            source_type="news_api",
        )
        == "supports"
    )
    assert (
        stance.classify(
            "Flood Pune India viral video claim",
            (
                "Fact Check: Video Shows Bhatghar Dam In Pune Not A Dam On The India Nepal "
                "Border misleading claim viral video"
            ),
            verdict_hint="False",
            source_type="factcheck_api",
        )
        == "contradicts"
    )
    assert "India launches" in build_search_keywords(
        "India launches the new space satellite from Sriharikota today", max_terms=6
    )
    assert stance.classify("Apple harvest rises", "Ocean tide levels in Pacific") == "unrelated"


@pytest.mark.asyncio
async def test_link_check_allowlist_ssrf_and_http_validation() -> None:
    allowlist = get_allowlisted_domains()
    assert is_allowlisted_url("https://marathi.boomlive.in/fact-check/abc", allowlist) is True
    assert is_allowlisted_url("https://untrusted-blog.invalid/post", allowlist) is False

    cleaned = strip_tracking_params("https://www.boomlive.in/a?utm_source=x&fbclid=y&id=5")
    assert cleaned == "https://www.boomlive.in/a?id=5"

    # SSRF blocks loopback even if allowlist overridden
    ssrf_res = await validate_evidence_url("http://127.0.0.1/secret", allowlist={"127.0.0.1"})
    assert ssrf_res.ok is False
    assert ssrf_res.reason == "ssrf_blocked"

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ok":
            return httpx.Response(200)
        if request.url.path == "/head-405":
            if request.method == "HEAD":
                return httpx.Response(405)
            return httpx.Response(200)
        if request.url.path == "/bad-redirect":
            return httpx.Response(302, headers={"location": "https://evil-site.invalid/spam"})
        return httpx.Response(404)

    transport = httpx.MockTransport(_handler)
    ok_res = await validate_evidence_url(
        "https://www.boomlive.in/ok",
        transport=transport,
        require_public_dns=False,
    )
    assert ok_res.ok is True and ok_res.status_code == 200

    fallback_res = await validate_evidence_url(
        "https://www.boomlive.in/head-405",
        transport=transport,
        require_public_dns=False,
    )
    assert fallback_res.ok is True

    dead_res = await validate_evidence_url(
        "https://www.boomlive.in/missing",
        transport=transport,
        require_public_dns=False,
    )
    assert dead_res.ok is False

    bad_redir = await validate_evidence_url(
        "https://www.boomlive.in/bad-redirect",
        transport=transport,
        require_public_dns=False,
    )
    assert bad_redir.ok is False and bad_redir.reason == "redirect_not_allowlisted"


@pytest.mark.asyncio
async def test_live_lookup_factcheck_and_news_dedupe() -> None:
    def _fc_handler(request: httpx.Request) -> httpx.Response:
        assert "factchecktools.googleapis.com" in str(request.url)
        return httpx.Response(
            200,
            json={
                "claims": [
                    {
                        "text": "Viral flood video from Pune",
                        "claimReview": [
                            {
                                "url": "https://www.boomlive.in/fact-check/pune?utm_source=fc",
                                "title": "Old flood video falsely linked to Pune",
                                "publisher": {"name": "BOOM Live"},
                                "reviewDate": "2024-07-18T00:00:00Z",
                                "textualRating": "False",
                            },
                            {
                                "url": "https://random-untrusted.invalid/fake",
                                "title": "Ignored untrusted domain",
                                "publisher": {"name": "Random"},
                            },
                        ],
                    }
                ]
            },
        )

    fc_hits = await lookup_google_factcheck(
        "Pune flood",
        lang="mr",
        api_key="dummy-key",
        transport=httpx.MockTransport(_fc_handler),
    )
    assert len(fc_hits) == 1
    assert fc_hits[0].url == "https://www.boomlive.in/fact-check/pune"
    assert fc_hits[0].verdict_hint == "False"

    def _news_handler(request: httpx.Request) -> httpx.Response:
        assert "newsapi.org" in str(request.url)
        return httpx.Response(
            200,
            json={
                "articles": [
                    {
                        "url": "https://www.boomlive.in/fact-check/pune",
                        "title": "Duplicate URL from NewsAPI",
                        "source": {"name": "BOOM Live"},
                        "publishedAt": "2024-07-18T10:00:00Z",
                        "description": "Duplicate check",
                    },
                    {
                        "url": "https://www.thehindu.com/news/official-alert",
                        "title": "Official civic update",
                        "source": {"name": "The Hindu"},
                        "publishedAt": "2024-07-19T10:00:00Z",
                        "description": "Official note",
                    },
                ]
            },
        )

    news_hits = await lookup_allowlisted_news(
        "Pune flood",
        api_key="dummy-news-key",
        transport=httpx.MockTransport(_news_handler),
    )
    merged = dedupe_candidates(fc_hits + news_hits)
    assert len(merged) == 2


@pytest.mark.asyncio
async def test_mm_verifier_flagged_and_cannot_inject_urls() -> None:
    evidence = [
        EvidenceCandidate(
            doc_id="doc-1",
            title="BOOM Fact Check",
            url="https://www.boomlive.in/fact-check/pune",
            publisher="BOOM Live",
            date="2024-07-18",
            snippet="Old 2021 Chennai flood video misattributed to Pune.",
            similarity=0.91,
        )
    ]

    # Disabled when USE_MM_LLM=false
    disabled_res = await verify_with_mm_llm("Pune flood viral", evidence, use_mm_llm=False)
    assert disabled_res is None

    def _gemini_handler(request: httpx.Request) -> httpx.Response:
        assert "generativelanguage.googleapis.com" in str(request.url)
        payload = {
            "claim": "Pune flood happened today",
            "supported": "contradicted",
            "confidence": 0.92,
            "rationale": "Contradicted by doc-1; see https://hallucinated.invalid/fake for more.",
            "cited_doc_ids": ["doc-1", "invented-doc-99"],
        }
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]},
        )

    res = await verify_with_mm_llm(
        "Pune flood happened today",
        evidence,
        use_mm_llm=True,
        api_key="dummy-gemini-key",
        transport=httpx.MockTransport(_gemini_handler),
    )
    assert res is not None
    assert "https://hallucinated.invalid" not in res.rationale
    assert "[URL_REMOVED]" in res.rationale
    assert res.cited_doc_ids == ["doc-1"]
    assert detect_classifier_disagreement(85, res) is True
    assert detect_classifier_disagreement(20, res) is False

    empty_payload = {
        "claim": "Metro train timetable updated",
        "supported": "insufficient",
        "confidence": 0.6,
        "rationale": "Standard civic transit announcement; awaiting external source links.",
        "cited_doc_ids": [],
    }
    empty_res = await verify_with_mm_llm(
        "Metro train timetable updated in Pune",
        [],
        use_mm_llm=True,
        api_key="dummy-gemini-key",
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": [{"text": json.dumps(empty_payload)}]}}]
                },
            )
        ),
    )
    assert empty_res is not None
    assert empty_res.supported == "insufficient"
    assert "Standard civic transit" in empty_res.rationale


@pytest.mark.asyncio
async def test_rss_lookup_and_boolean_news_query() -> None:
    bool_q = build_boolean_news_query("Reserve Bank hikes repo rate monetary policy December")
    assert "AND (" in bool_q

    rss_xml = """<?xml version="1.0" encoding="UTF-8" ?>
    <rss version="2.0"><channel>
      <item>
        <title>RBI MPC hikes repo rate by 50 bps in monetary review</title>
        <link>https://www.thehindu.com/business/rbi-repo-hike-test?utm_source=rss</link>
        <description>Reserve Bank announced policy decision in Mumbai.</description>
        <pubDate>Tue, 08 Dec 2026 07:00:00 GMT</pubDate>
      </item>
      <item>
        <title>Unverified blog rumor on RBI rate</title>
        <link>https://random-untrusted-blog.invalid/post</link>
        <description>Clickbait claim</description>
      </item>
    </channel></rss>"""

    hits = await lookup_allowlisted_rss(
        "Reserve Bank RBI hikes repo rate",
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, text=rss_xml)),
    )
    assert len(hits) >= 1
    assert hits[0].url == "https://www.thehindu.com/business/rbi-repo-hike-test"
    assert hits[0].source_type == "rss"
    assert hits[0].verdict_hint == "credible"
    assert (
        LexicalStanceClassifier().classify(
            "Reserve Bank RBI hikes repo rate",
            hits[0].snippet,
            verdict_hint=hits[0].verdict_hint,
            source_type=hits[0].source_type,
        )
        == "supports"
    )
