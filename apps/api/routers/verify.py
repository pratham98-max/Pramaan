"""Verification router wiring parallel branches, evidence, fusion, and explainability."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import asdict, replace
from io import BytesIO
from typing import Annotated, Any, TypeVar
from urllib.parse import urljoin, urlsplit

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from PIL import Image

from apps.api.branches.base import BranchResult
from apps.api.branches.image import strip_exif_bytes
from apps.api.core.config import Settings, get_settings
from apps.api.core.lang import (
    SupportedLang,
    detect_language,
    is_romanised_indic,
    normalize_text,
)
from apps.api.core.logging import log_verification_event
from apps.api.core.rate_limit import enforce_rate_limit
from apps.api.core.security import hash_text, is_safe_public_url, public_address
from apps.api.db.models import VerificationRecord
from apps.api.evidence.claim_extract import extract_claims
from apps.api.evidence.link_check import validate_evidence_url
from apps.api.evidence.live_lookup import (
    SearchIncompleteError,
    dedupe_candidates,
    is_rated_factcheck,
    lookup_allowlisted_news,
    lookup_allowlisted_rss,
    lookup_factchecks_by_picture,
    lookup_google_factcheck,
)
from apps.api.evidence.retrieve import EvidenceCandidate
from apps.api.evidence.reverse_image import (
    ReverseImageMatch,
    evaluate_stale_image,
)
from apps.api.evidence.stance import post_negates
from apps.api.evidence.wikipedia import look_up
from apps.api.explain.reasons import build_reasons
from apps.api.explain.text_shap import explain_text_shap
from apps.api.fusion.early import combine_branch_results
from apps.api.llm.mm_verifier import (
    claim_in_english,
    gemini_enabled,
    mm_llm_enabled,
    pick_sentence,
    read_image_text,
    verify_with_mm_llm,
)
from apps.api.schemas.verify import (
    BranchesOutput,
    BranchScore,
    EvidenceItem,
    ExplanationData,
    ImageComparison,
    TokenHighlight,
    VerifyMeta,
    VerifyResponse,
    WikipediaNote,
)
from ml.image.ela import compute_dhash

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["verify"])


def _to_branch_score(res: BranchResult) -> BranchScore:
    status_val = res.status if res.status in {"ok", "skipped", "unavailable"} else "unavailable"
    return BranchScore(
        score=max(0.0, min(1.0, float(res.score))),
        status=status_val,
        summary=res.summary[:240],
    )


def _safe_branch_result(raw: Any, label: str) -> BranchResult:
    if isinstance(raw, BaseException):
        # The type only: an error message can quote the post.
        logger.warning("%s check crashed: %s", label, type(raw).__name__)
        return BranchResult(score=0.5, status="unavailable", summary=f"{label} check unavailable")
    if isinstance(raw, BranchResult):
        return raw
    return BranchResult(score=0.5, status="unavailable", summary=f"{label} check unavailable")


Translation = Callable[[], Awaitable[str]]
T = TypeVar("T")


def _translate_once(request: Request, query: str) -> Translation:
    """The claim in English, asked for at most once per post however many checks need it."""
    task: asyncio.Task[str] | None = None

    async def english() -> str:
        nonlocal task
        if task is None:
            transport = getattr(request.app.state, "gemini_transport", None)
            task = asyncio.create_task(claim_in_english(query, transport=transport))
        return await task

    return english


async def _words_in_picture(request: Request, image_bytes: bytes) -> str | None:
    """The message written in the picture, "" when it has none, None when it could not be read."""
    try:
        clean = await _on_image(request, strip_exif_bytes, image_bytes)  # no camera data leaves
        transport = getattr(request.app.state, "gemini_transport", None)
        words = await read_image_text(clean, transport=transport)
    except Exception as exc:
        logger.warning("picture not read: %s", type(exc).__name__)
        return None
    return normalize_text(normalize_text(words)[: get_settings().max_text_chars])


async def _check_caption(
    request: Request,
    branch: Any,
    text: str,
    lang: SupportedLang,
    image_bytes: bytes | None,
    translation: Translation,
) -> BranchResult:
    """Compare image and caption; in English for a language the model cannot read (ADR-0015)."""
    measured = getattr(branch, "languages", None)  # None: every language
    if image_bytes and measured is not None and lang not in measured:
        try:
            if english := await translation():
                text, lang = english, "en"
        except Exception as exc:
            logger.warning("caption not translated: %s", type(exc).__name__)
    inputs = {"text": text, "image_bytes": image_bytes, "lang": lang}
    result: BranchResult = (
        await _on_image(request, branch.predict, inputs)
        if image_bytes
        else await asyncio.to_thread(branch.predict, inputs)
    )
    return result


async def _search_fact_checks(
    request: Request, query: str, lang: SupportedLang, translation: Translation
) -> tuple[list[EvidenceCandidate], bool]:
    """Google's fact-checks for the claim, and whether every search completed.

    Most fact-checks are in English, so a post in another language is also searched in English
    (ADR-0013), even when its own language found a rating: that one may be about another claim.
    So is Hindi or Marathi typed in English letters, which matches no fact-check as it is.
    """
    transport = getattr(request.app.state, "factcheck_transport", None)

    async def search(claim: str, language: str) -> tuple[list[EvidenceCandidate], bool]:
        try:
            return await lookup_google_factcheck(claim, lang=language, transport=transport), True
        except SearchIncompleteError as exc:  # keep what was found, but never store the result
            return exc.found, False

    if lang == "en" and not is_romanised_indic(query):
        return await search(query, lang)
    # Both at once: one after the other they took up to 28 s.
    own, translated = await asyncio.gather(
        search(query, lang), translation(), return_exceptions=True
    )
    if isinstance(own, BaseException):
        raise own
    found, complete = own
    try:
        if isinstance(translated, BaseException):
            raise translated
        english = translated
        more, english_complete = await search(english, "en")
    except Exception as exc:
        logger.warning("English fact-check search failed: %s", type(exc).__name__)
        english, more, english_complete = "", [], False
    if not english_complete:  # a rating in the post's own language is enough (before ADR-0013)
        complete = any(is_rated_factcheck(c) for c in found)
    return found + [replace(c, english_claim=english) for c in more], complete


def _main_claim(claims: list[str], text: str) -> str:
    return claims[0] if claims else text[:200]


async def _search_by_picture(request: Request, image_url: str | None) -> list[EvidenceCandidate]:
    """Fact-checks that show the post's picture.

    An address inside this network, or one with a password in it, stays here.
    """
    if not image_url or urlsplit(image_url).username is not None:
        return []
    if getattr(request.app.state, "require_public_dns", True) and not await asyncio.to_thread(
        is_safe_public_url, image_url
    ):
        return []
    transport = getattr(request.app.state, "factcheck_transport", None)
    return await lookup_factchecks_by_picture(image_url, transport=transport)


WIKIPEDIA_SECONDS = 10.0  # an extra: a slow one must not hold back the result
ANSWER_BY_SECONDS = 50.0  # no extras after this: the popup gives up after 60 s


async def _ask_wikipedia(
    request: Request,
    claim: str,
    lang: SupportedLang,
    translation: Translation,
    reader_lang: SupportedLang,
    seconds: float,
) -> tuple[WikipediaNote | None, bool]:
    """Wikipedia's sentence about the claim, if one settles it, and whether the search completed."""
    state = request.app.state

    async def pick(english: str, sentences: list[str]) -> tuple[int, str] | None:
        gemini = getattr(state, "gemini_transport", None)
        return await pick_sentence(
            english, sentences, lang=reader_lang, translate_by=translate_by, transport=gemini
        )

    if not gemini_enabled():
        return None, True
    if seconds <= 0:
        return None, False
    # A little earlier than the limit for all of it, which would throw the found sentence away.
    translate_by = asyncio.get_running_loop().time() + seconds - 0.5
    try:
        async with asyncio.timeout(seconds):
            own_words = lang == "en" and not is_romanised_indic(claim)
            english = claim if own_words else await translation()
            transport = getattr(state, "wikipedia_transport", None)
            found = await look_up(english, pick, transport=transport) if english else None
    except Exception as exc:
        logger.warning("Wikipedia not used: %s", type(exc).__name__)
        return None, False
    if found is None:
        return None, True
    note = WikipediaNote.model_validate(asdict(found) | {"lang": reader_lang})
    return note, reader_lang == "en" or bool(note.translation)


async def _gather_evidence(
    *,
    request: Request,
    claims: list[str],
    lang: SupportedLang,
    text: str,
    translation: Translation | None = None,
    image_url: str | None = None,
) -> tuple[list[EvidenceItem], list[EvidenceCandidate], bool]:
    """Return the shown evidence, its candidates, and whether every search for ratings completed."""
    query = _main_claim(claims, text)
    retriever = getattr(request.app.state, "retriever", None)
    feed = getattr(request.app.state, "feed_retriever", None)
    stance_clf = getattr(request.app.state, "stance_classifier", None)
    news_transport = getattr(request.app.state, "news_transport", None)
    rss_transport = getattr(request.app.state, "rss_transport", None)
    link_transport = getattr(request.app.state, "link_transport", None)
    require_public_dns = bool(getattr(request.app.state, "require_public_dns", True))
    skip_link_http = bool(getattr(request.app.state, "skip_link_http_check", False))

    local_task = (
        asyncio.to_thread(retriever.retrieve, text, 5)
        if retriever is not None
        else asyncio.sleep(0, result=[])
    )
    translate = translation or _translate_once(request, query)
    fc_task = _search_fact_checks(request, query, lang, translate)

    async def search_feed() -> list[EvidenceCandidate]:
        if not feed:
            return []
        if lang != "en" or not is_romanised_indic(query):
            return list(await asyncio.to_thread(feed.retrieve, query, 4))
        # The file is searched by meaning, which does not work for Hindi typed in English letters.
        english = await translate()
        found = await asyncio.to_thread(feed.retrieve, english, 4)
        return [replace(c, english_claim=english) for c in found]

    feed_task = search_feed()
    news_task = lookup_allowlisted_news(query, lang=lang, transport=news_transport)
    rss_task = (
        lookup_allowlisted_rss(query, transport=rss_transport)
        if (rss_transport is not None or news_transport is None)
        else asyncio.sleep(0, result=[])
    )

    picture_task = _search_by_picture(request, image_url)

    ev_batches: list[Any] = list(
        await asyncio.gather(
            local_task,
            fc_task,
            feed_task,
            news_task,
            rss_task,
            picture_task,
            return_exceptions=True,
        )
    )
    fc_complete = True
    if isinstance(ev_batches[1], tuple):
        ev_batches[1], fc_complete = ev_batches[1]
    # Only a fact-checker's rating moves the verdict, so only a lost rating makes it incomplete.
    # Ratings come from our index, Google's search, Google's file and Google's search by picture.
    ratings = (*ev_batches[:3], ev_batches[5])
    complete = fc_complete and not any(isinstance(b, BaseException) for b in ratings)
    names = ("index", "fact-check", "fact-check file", "news", "RSS", "picture")
    for name, batch in zip(names, ev_batches, strict=True):
        if isinstance(batch, BaseException):
            logger.warning("%s search failed: %s", name, type(batch).__name__)
    min_similarity = getattr(retriever, "min_similarity", 0.50)
    candidates: list[EvidenceCandidate] = []
    for batch in ev_batches:
        if isinstance(batch, list):
            for cand in batch:
                if cand.source_type == "corpus" and cand.similarity < min_similarity:
                    continue
                candidates.append(cand)

    # Live results first: corpus similarities run higher but are not judged, so ranking by
    # similarity alone would push every live verdict out. At most three corpus matches are kept,
    # counted after link checks so a dead link is replaced by the next match.
    ranked = dedupe_candidates(candidates)
    live = [c for c in ranked if c.source_type != "corpus"]
    # Stable: the 5-item cut keeps ratings, those whose words match the post first.
    live.sort(key=lambda c: (not is_rated_factcheck(c), c.by_meaning))
    deduped = live + [c for c in ranked if c.source_type == "corpus"]
    if not deduped:
        return [], [], complete

    blocked: set[int] = set()
    if skip_link_http:
        valid_candidates = deduped
    else:
        checks = await asyncio.gather(
            *[
                validate_evidence_url(
                    c.url,
                    transport=link_transport,
                    require_public_dns=require_public_dns,
                    # Google Fact Check lists the publisher's own review; BOOM and others
                    # answer 403 to every automated check (docs/report/ERROR_ANALYSIS.md EA-19).
                    # Only for a rating that is used: see `blocked` below for the rest.
                    accept_forbidden=c.source_type == "factcheck_api" and bool(c.verdict_hint),
                )
                for c in deduped
            ],
            return_exceptions=True,
        )
        if any(
            is_rated_factcheck(cand)
            and (
                isinstance(chk, BaseException)
                or chk.status_code is None
                or chk.status_code == 429
                or chk.status_code >= 500
            )
            for cand, chk in zip(deduped, checks, strict=True)
        ):
            complete = False  # a rating was found, but its page could not be checked just now
        valid_candidates = [
            cand
            for cand, chk in zip(deduped, checks, strict=True)
            if not isinstance(chk, BaseException) and chk.ok
        ]
        # Links that passed only because 403 was accepted; kept only if the rating decides
        # the stance ("Partly true" or a denial-blocked rating ends up "related").
        blocked = {
            id(cand)
            for cand, chk in zip(deduped, checks, strict=True)
            if not isinstance(chk, BaseException) and chk.ok and chk.status_code == 403
        }

    items: list[EvidenceItem] = []
    retained: list[EvidenceCandidate] = []
    corpus_kept = 0
    for cand in valid_candidates:
        if len(items) == 5:
            break
        if cand.source_type == "corpus" and corpus_kept == 3:
            continue
        ev_text = f"{cand.title} {cand.snippet}".strip()
        # An unrated fact-check is shown, not judged (docs/results/stance_eval.json); word
        # overlap would also drop matches written in another language than the post.
        unrated = cand.source_type == "corpus" and cand.verdict_hint is None
        stance = (
            "related"
            if unrated or stance_clf is None
            else stance_clf.classify(
                # Found by meaning, often in another language, so shared words are not required.
                ev_text if cand.by_meaning else cand.english_claim or query,
                ev_text,
                verdict_hint=cand.verdict_hint,
                source_type=cand.source_type,
            )
        )
        if stance == "unrelated":
            continue
        # A fact-check's snippet is the claim it checked; a corpus document has no such text.
        checked = cand.snippet if cand.source_type == "factcheck_api" else ""
        if post_negates(cand.english_claim or text, checked):
            stance = "related"
        if id(cand) in blocked and stance not in ("supports", "contradicts"):
            continue
        corpus_kept += cand.source_type == "corpus"
        retained.append(replace(cand, link_blocked=id(cand) in blocked))
        items.append(
            EvidenceItem(
                title=cand.title,
                url=cand.url,
                publisher=cand.publisher,
                date=cand.date,
                stance=stance,
                similarity=cand.similarity,
            )
        )
    return items, retained, complete


def _rating_counts(
    item: EvidenceItem, cand: EvidenceCandidate, proves: dict[str, str], unsure: bool = False
) -> bool:
    """Whether a rating says something about the post itself, not only about its topic.

    The AI can only set a rating aside, never add one (ADR-0012). Without its answer a rating
    counts only if it was found by the post's own words: a translation may say something else, and
    a match by meaning may only share the topic. When the AI found too little evidence (`unsure`),
    no rating confirms the post, even one its answer leaves out.
    """
    needed = {"contradicts": "refutes", "supports": "confirms"}.get(item.stance)
    if needed is None:
        return True
    if unsure and item.stance == "supports":
        return False
    answer = proves.get(cand.doc_id)
    if answer is None:
        return not (cand.english_claim or cand.by_meaning)
    return answer == needed


async def _gather_reverse_matches(
    request: Request,
    image_bytes: bytes | None,
    dhash: str | None,
) -> list[ReverseImageMatch]:
    if not image_bytes or not dhash:
        return []
    local_phash = getattr(request.app.state, "local_phash", None)
    ext_rev = getattr(request.app.state, "external_reverse_image", None)

    tasks = []
    if local_phash is not None:
        tasks.append(local_phash.search(image_bytes, dhash))
    if ext_rev is not None:
        tasks.append(ext_rev.search(image_bytes, dhash))
    if not tasks:
        return []

    results = await asyncio.gather(*tasks, return_exceptions=True)
    matches: list[ReverseImageMatch] = []
    for res in results:
        if isinstance(res, list):
            matches.extend(res)
    return matches


def _persist_verification(request: Request, resp: VerifyResponse, post_hash: str) -> bool:
    """Store the result; False when that failed."""
    session_factory = getattr(request.app.state, "db_session_factory", None)
    if session_factory is None:
        return True
    try:
        with session_factory() as session:
            rec = VerificationRecord(
                id=resp.verification_id,
                post_hash=post_hash,
                lang=resp.detected_lang,
                score=resp.score,
                band=resp.band,
                model_versions_json=json.dumps(resp.model_versions),
            )
            session.add(rec)
            session.commit()
    except Exception as exc:  # the user still gets the finished result
        logger.error("%s not saved: %s", resp.verification_id, type(exc).__name__)
        return False
    return True


IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")
MAX_PIXELS = 20_000_000  # a 0.13 MB file with 36 million pixels used 2.1 GB of memory
MAX_ASPECT = 50  # CLIP scales the short side to 224: 20000 x 10 pixels would become 448000 x 224
# Every scan of a JPEG goes over the whole picture again; a normal photo has about 10. 200 scans
# of 20 megapixels, only 45 KB, took ten times longer than a photo.
MAX_JPEG_SCANS = 200
MAX_SCANNED_PIXELS = 20 * MAX_PIXELS
JPEG_MARKER = re.compile(rb"\xff+([\x01-\xcf\xd8-\xfe])")  # not 00 and D0-D7: part of the picture
IMAGE_FETCH_SECONDS = 15.0  # for the whole download: 5 MB on a slow line, redirects included
UNPACKED_BY_HTTPX = re.compile("gzip|deflate|br|zstd", re.IGNORECASE)


def _jpeg_scans(raw: bytes) -> int:
    """Scans up to the end of the picture: the video in a motion photo has such bytes by chance."""
    scans, pos = 0, 2
    while (marker := JPEG_MARKER.search(raw, pos)) and marker[1] != b"\xd9":
        scans += marker[1] == b"\xda"
        pos = marker.end() + int.from_bytes(raw[marker.end() : marker.end() + 2], "big")
    return scans


def _image_dhash(raw: bytes) -> str | None:
    """dHash of an image, or None when it is damaged, too large or narrow, or another format."""
    try:
        with Image.open(BytesIO(raw), formats=IMAGE_FORMATS) as img:
            if img.width * img.height > MAX_PIXELS or max(img.size) > MAX_ASPECT * min(img.size):
                return None
            scans = _jpeg_scans(raw) if raw.startswith(b"\xff\xd8") else 0
            if scans > MAX_JPEG_SCANS or scans * img.width * img.height > MAX_SCANNED_PIXELS:
                return None
        return compute_dhash(raw)
    except Exception:  # Pillow raises many types on a damaged file, some not OSError
        return None


async def _on_image(request: Request, work: Callable[..., T], *args: Any) -> T:
    """Run image work in a thread, for two images at a time: each can need 0.7 GB."""
    async with request.app.state.image_slots:
        return await asyncio.to_thread(work, *args)


async def _get_limited(
    client: httpx.AsyncClient,
    url: httpx.URL,
    headers: dict[str, str],
    extensions: dict[str, Any],
    limit: int,
) -> tuple[httpx.Response, bytes]:
    """The response and its body; the body is empty when it is compressed or over `limit` bytes.

    1 KB of nested gzip unpacks to gigabytes, and images are compressed already.
    """
    body = bytearray()
    headers = headers | {"Accept-Encoding": "identity"}
    async with client.stream("GET", url, headers=headers, extensions=extensions) as resp:
        if UNPACKED_BY_HTTPX.search(resp.headers.get("content-encoding", "")):
            return resp, b""
        async for chunk in resp.aiter_bytes():
            body += chunk
            if len(body) > limit:
                return resp, b""
    return resp, bytes(body)


async def _fetch_image_from_url(
    url: str,
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    require_public_dns: bool = True,
) -> bytes | None:
    """Safely download a remote image (SSRF-checked, <= 15 s, <= 5 MB, allowed MIME)."""
    current_url = url.strip()
    if not current_url:
        return None
    try:
        async with (
            asyncio.timeout(IMAGE_FETCH_SECONDS),
            httpx.AsyncClient(timeout=5.0, follow_redirects=False, transport=transport) as client,
        ):
            for _ in range(3):
                target, headers, extensions = httpx.URL(current_url), {}, {}
                if require_public_dns:
                    address = await asyncio.to_thread(public_address, current_url)
                    if address is None:
                        return None
                    headers = {"Host": target.netloc.decode("ascii")}
                    extensions = {"sni_hostname": target.host}
                    target = target.copy_with(host=address)
                resp, raw = await _get_limited(
                    client, target, headers, extensions, settings.max_image_bytes
                )
                if resp.status_code in {301, 302, 303, 307, 308}:
                    location = resp.headers.get("location", "").strip()
                    if not location:
                        return None
                    current_url = urljoin(current_url, location)
                    continue
                if resp.status_code != 200:
                    return None
                if not raw:  # empty, or over the size limit
                    return None
                ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                if ctype and ctype not in settings.allowed_image_mime_types:
                    return None
                return raw
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError, ValueError):
        return None
    return None


@router.post("/verify", response_model=VerifyResponse, dependencies=[Depends(enforce_rate_limit)])
async def verify_post(
    request: Request,
    text: Annotated[str, Form()] = "",
    image: Annotated[UploadFile | None, File()] = None,
    image_url: Annotated[str | None, Form()] = None,
    meta: Annotated[str | None, Form()] = None,
) -> VerifyResponse:
    """Verify a social-media post across parallel text, image, metadata, and evidence branches.

    Without text, the words written in the picture are checked instead.
    """
    start_ns = time.perf_counter_ns()
    settings = get_settings()

    normalized_text = normalize_text(text)
    typed = bool(normalized_text)
    if len(normalized_text) > settings.max_text_chars:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Text exceeds maximum length of {settings.max_text_chars} characters.",
        )

    parsed_meta = VerifyMeta()
    if meta:
        try:
            parsed_meta = VerifyMeta.model_validate(json.loads(meta))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid meta JSON payload.",
            ) from exc

    image_bytes: bytes | None = None
    dhash: str | None = None
    if image is not None:
        content_type = (image.content_type or "").lower()
        if content_type not in settings.allowed_image_mime_types:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Unsupported image format. Allowed: jpeg, png, webp.",
            )
        raw_bytes = await image.read()
        if len(raw_bytes) > settings.max_image_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Image exceeds maximum allowed size of 5 MB.",
            )
        if len(raw_bytes) > 0:
            dhash = await _on_image(request, _image_dhash, raw_bytes)
            if dhash is None:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail="Image is damaged or has too many pixels.",
                )
            image_bytes = raw_bytes
    elif image_url:
        fetched = await _fetch_image_from_url(
            image_url,
            settings,
            transport=getattr(request.app.state, "image_transport", None),
            require_public_dns=getattr(request.app.state, "require_public_dns", True),
        )
        if fetched:
            dhash = await _on_image(request, _image_dhash, fetched)
            image_bytes = fetched if dhash else None

    if not typed and image_bytes is None:
        if image_url:  # the popup then asks the user to attach the picture
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="The picture could not be loaded from its link.",
            )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A post needs text or a picture.",
        )
    detected_lang = detect_language(normalized_text)
    reason_lang: SupportedLang = parsed_meta.ui_lang or detected_lang
    # The exact bytes, not the dHash: an edited copy or other EXIF has the same dHash.
    image_key = hashlib.sha256(image_bytes).hexdigest() if image_bytes else "none"
    post_hash = hash_text(normalized_text or image_key, settings.hash_salt)
    # As JSON: joined with ":", another date and link could give the same key.
    cache_key = json.dumps(
        [
            post_hash,
            image_key,
            reason_lang,
            parsed_meta.claimed_date,
            parsed_meta.source_url,
            hash_text(image_url, settings.hash_salt) if image_url else None,
        ]
    )

    verify_cache = getattr(request.app.state, "verify_cache", None)
    if verify_cache is not None:
        cached = verify_cache.get(cache_key)
        if isinstance(cached, VerifyResponse):
            log_verification_event(
                verification_id=cached.verification_id,
                post_hash=post_hash,
                lang=cached.detected_lang,
                score=cached.score,
                band=cached.band,
                latency_ms=1,
                cache_hit=True,
            )
            return cached

    image_text: str | None = None
    missing_text: str | None = None
    if not typed and image_bytes is not None:
        image_text = await _words_in_picture(request, image_bytes)
        normalized_text = image_text or ""
        detected_lang = detect_language(normalized_text)
        reason_lang = parsed_meta.ui_lang or detected_lang
        if not normalized_text:
            missing_text = "IMAGE_TEXT_NOT_READ" if image_text is None else "NO_TEXT_IN_IMAGE"

    text_branch = request.app.state.text_branch
    image_branch = request.app.state.image_branch
    consistency_branch = request.app.state.consistency_branch
    metadata_branch = request.app.state.metadata_branch

    claims = extract_claims(normalized_text)
    meta_dict = parsed_meta.model_dump()

    text_task = asyncio.to_thread(
        text_branch.predict, {"text": normalized_text, "lang": detected_lang}
    )
    image_inputs = {"image_bytes": image_bytes}
    image_task = (
        _on_image(request, image_branch.predict, image_inputs)
        if image_bytes  # a post without an image does not wait for other people's images
        else asyncio.to_thread(image_branch.predict, image_inputs)
    )
    translation = _translate_once(request, _main_claim(claims, normalized_text))
    no_caption = BranchResult(score=0.0, status="skipped", summary="The picture has no caption")
    cons_task = (
        _check_caption(
            request, consistency_branch, normalized_text, detected_lang, image_bytes, translation
        )
        if typed
        else asyncio.sleep(0, result=no_caption)
    )
    meta_task = asyncio.to_thread(metadata_branch.predict, {"meta": meta_dict})
    ev_task = (
        _gather_evidence(
            request=request,
            claims=claims,
            lang=detected_lang,
            text=normalized_text,
            translation=translation,
            image_url=image_url,
        )
        if normalized_text or image_url
        else asyncio.sleep(0, result=([], [], True))
    )
    rev_task = _gather_reverse_matches(request, image_bytes, dhash)

    branch_raw: tuple[Any, ...] = await asyncio.gather(
        text_task, image_task, cons_task, meta_task, ev_task, rev_task, return_exceptions=True
    )
    text_raw, img_raw, cons_raw, meta_raw, ev_raw, rev_raw = branch_raw
    crashed = any(isinstance(raw, BaseException) for raw in branch_raw)

    text_res = _safe_branch_result(text_raw, "Text")
    image_res = _safe_branch_result(img_raw, "Image")
    cons_res = _safe_branch_result(cons_raw, "Consistency")
    meta_res = _safe_branch_result(meta_raw, "Metadata")
    if isinstance(ev_raw, tuple):
        evidence_items, mm_candidates, evidence_complete = ev_raw
    else:
        evidence_items, mm_candidates, evidence_complete = [], [], False
        logger.warning("evidence search crashed: %s", type(ev_raw).__name__)
    rev_matches: list[ReverseImageMatch] = rev_raw if isinstance(rev_raw, list) else []

    stale_res = evaluate_stale_image(
        claimed_date=parsed_meta.claimed_date,
        exif_date=image_res.features.get("exif_date"),
        matches=rev_matches,
    )

    # Evidence-grounded MM-LLM verifier (controlled by USE_MM_LLM)
    mm_output = await verify_with_mm_llm(
        normalized_text,
        mm_candidates,
        image_bytes=image_res.features.get("clean_bytes") if image_bytes else None,
        image_mime_type="image/png",
        transport=getattr(request.app.state, "gemini_transport", None),
        lang=reason_lang,
        has_caption=typed,
    )

    if mm_output is not None and not typed:
        # The words are the picture's own, so it cannot contradict them as it can a caption.
        own_words: dict[str, Any] = {"image_matches_caption": None, "caption_finding": None}
        if missing_text:  # nothing was claimed, so there is nothing to give reasons for
            own_words["rationale"] = ""
        mm_output = mm_output.model_copy(update=own_words)

    mm_failed = mm_output is None and mm_llm_enabled()
    mm_complete = not mm_failed
    if mm_output is not None:
        matched = {check.doc_id for check in mm_output.fact_checks}
        if any(
            item.stance in ("supports", "contradicts") and cand.doc_id not in matched
            for item, cand in zip(evidence_items, mm_candidates, strict=True)
        ):
            mm_complete = False  # a rating counts, but Gemini did not say it is about this claim
    # A picture without words claims nothing that a rating could prove or refute.
    proves = mm_output.proves if mm_output is not None and not missing_text else {}
    unsure = mm_output is not None and mm_output.supported == "insufficient"
    unjudged = any(
        item.stance in ("supports", "contradicts")
        and cand.doc_id not in proves
        and not _rating_counts(item, cand, proves)
        for item, cand in zip(evidence_items, mm_candidates, strict=True)
    )
    evidence_items = [
        (
            item
            if _rating_counts(item, cand, proves, unsure)
            else item.model_copy(update={"stance": "related"})
        )
        for item, cand in zip(evidence_items, mm_candidates, strict=True)
        if _rating_counts(item, cand, proves, unsure) or not cand.link_blocked
    ]

    combined = combine_branch_results(
        text_res=text_res,
        image_res=image_res,
        consistency_res=cons_res,
        metadata_res=meta_res,
        evidence=evidence_items,
        stale_result=stale_res,
        mm_output=mm_output,
        mm_failed=mm_failed,
        unjudged_rating=unjudged and mm_output is not None and not missing_text,
        evidence_complete=evidence_complete,
        missing_text=missing_text,
        lang=reason_lang,
    )

    judged = any(ev.stance in ("supports", "contradicts") for ev in evidence_items)

    wikipedia, wikipedia_complete = None, True
    if combined.insufficient_evidence and normalized_text:
        # Gemini chooses the sentence. If it could not check the post, it will not answer now.
        backup = settings.models_config.get("llm", {}).get("backup_model")
        gemini_down = mm_output is None or mm_output.answered_by == backup
        spent = (time.perf_counter_ns() - start_ns) / 1e9
        wikipedia, wikipedia_complete = await _ask_wikipedia(
            request,
            _main_claim(claims, normalized_text),
            detected_lang,
            translation,
            reason_lang,
            0.0 if gemini_down else min(WIKIPEDIA_SECONDS, ANSWER_BY_SECONDS - spent),
        )

    # Generate explanations (SHAP + edit map + localized plain-language reasons)
    predict_fn = text_res.features.get("predict_credible_fn")
    token_highlights: list[TokenHighlight] = []
    if callable(predict_fn):
        token_highlights = await asyncio.to_thread(explain_text_shap, normalized_text, predict_fn)

    gradcam_png: str | None = None
    gradcam_alt: str | None = None
    if image_bytes is not None:
        try:
            gcam = await _on_image(request, image_branch.explain, image_bytes, image_res.features)
            gradcam_png = gcam.png_base64
            gradcam_alt = gcam.alt_text
        except Exception as exc:  # the heatmap is optional; keep the result without it
            logger.warning("heatmap not made: %s", type(exc).__name__)

    image_compare = (
        ImageComparison(
            earlier_url=stale_res.earliest_match.url,
            source=stale_res.earliest_match.source,
            first_seen_date=stale_res.earliest_match.first_seen_date[:10],
        )
        if stale_res.earliest_match is not None
        and (stale_res.stale_image_flag or stale_res.days_older is None)
        else None
    )

    reasons = build_reasons(
        combined.reason_flags,
        lang=reason_lang,
        details=combined.reason_details,
        photo_date=image_compare.first_seen_date if image_compare else "",
    )

    explanation = ExplanationData(
        token_highlights=token_highlights,
        gradcam_png_base64=gradcam_png,
        gradcam_alt=gradcam_alt,
        stale_image_flag=stale_res.stale_image_flag,
        image_compare=image_compare,
    )

    retrieval_ok = evidence_complete or judged
    retrieval_branch_score = BranchScore(
        score=combined.retrieval_score,
        status="ok" if retrieval_ok else "unavailable",
        summary=(
            combined.retrieval_summary
            if retrieval_ok
            else "Fact-check search unavailable; try again"
        ),
    )
    if missing_text and not evidence_items and retrieval_ok:
        retrieval_branch_score = BranchScore(
            score=combined.retrieval_score, status="skipped", summary="No text to search for"
        )
    elapsed_ms = max(1, int((time.perf_counter_ns() - start_ns) / 1_000_000))
    ver_id = f"pramaan-{uuid.uuid4().hex[:12]}"

    response = VerifyResponse(
        verification_id=ver_id,
        detected_lang=detected_lang,
        score=combined.score,
        band=combined.band,
        insufficient_evidence=combined.insufficient_evidence,
        branches=BranchesOutput(
            text=_to_branch_score(text_res),
            image=_to_branch_score(image_res),
            consistency=_to_branch_score(cons_res),
            metadata=_to_branch_score(meta_res),
            retrieval=retrieval_branch_score,
        ),
        reasons=reasons,
        evidence=evidence_items,
        explanations=explanation,
        image_text=image_text or None,
        wikipedia=wikipedia,
        model_versions={
            "pipeline": str(settings.models_config.get("version", "0.1.0")),
            "text": text_branch.model_name,
            "image": image_branch.model_name,
            "consistency": consistency_branch.model_name,
            "retrieval": getattr(request.app.state.retriever, "version", "unknown"),
        },
        latency_ms=elapsed_ms,
        is_stub=False,
    )

    saved = _persist_verification(request, response, post_hash)
    # Never cache a result made without a check that was down: the outage would last 24 hours.
    # Nor one that was not saved: a repeat would get an id that has no record.
    complete = (
        evidence_complete
        and mm_complete
        and wikipedia_complete
        and missing_text != "IMAGE_TEXT_NOT_READ"
    )
    if verify_cache is not None and complete and not crashed and saved:
        verify_cache.set(cache_key, response)
    explain_cache = getattr(request.app.state, "explain_cache", None)
    if explain_cache is not None:
        explain_cache.set(ver_id, explanation)

    log_verification_event(
        verification_id=ver_id,
        post_hash=post_hash,
        lang=detected_lang,
        score=response.score,
        band=response.band,
        latency_ms=elapsed_ms,
        cache_hit=False,
    )
    return response


@router.get("/verify/{verification_id}/explain", response_model=ExplanationData)
async def get_explanation(request: Request, verification_id: str) -> ExplanationData:
    """Retrieve cached explanation payload for a verification ID."""
    explain_cache = getattr(request.app.state, "explain_cache", None)
    cached = explain_cache.get(verification_id) if explain_cache is not None else None
    if isinstance(cached, ExplanationData):
        return cached
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Explanation not found or expired.",
    )
