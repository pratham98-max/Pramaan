"""Unit tests for Phase 3: image forensics, mCLIP consistency, OOC pairs, and STALE_IMAGE."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import httpx
import numpy as np
import pytest
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from apps.api.evidence.reverse_image import (
    ExternalReverseImageBackend,
    LocalPHashBackend,
    ReverseImageMatch,
    evaluate_stale_image,
    get_stale_days_threshold,
)
from ml.consistency.clip_score import MClipScorer
from ml.consistency.cosmos_eval import (
    ConsistencyRecord,
    evaluate_consistency_scores,
    evaluate_cosmos,
)
from ml.consistency.synth_ooc import SourceMediaItem, generate_ooc_pairs
from ml.image.ela import compute_dhash, compute_ela_features, extract_exif_metadata
from ml.image.eval_crossdataset import render_crossdataset_markdown, run_crossdataset_ela_eval


def _make_jpeg_bytes(
    tampered: bool = False, exif_date: str | None = None, textured: bool = False
) -> bytes:
    img = Image.new("RGB", (64, 64), color=(50, 90, 140))
    if textured:  # vertical columns: a flat image's dHash is (nearly) all zeros
        for x in range(0, 64, 7):
            ImageDraw.Draw(img).rectangle([x, 0, x + 2, 64], fill=(220, 230, 240))
    if tampered:
        draw = ImageDraw.Draw(img)
        draw.rectangle([16, 16, 48, 48], fill=(245, 245, 245))
    buf = BytesIO()
    if exif_date:
        exif = Image.Exif()
        exif[306] = exif_date  # DateTime
        exif[305] = "Adobe Photoshop 24.0"  # Software
        img.save(buf, format="JPEG", quality=95, exif=exif)
    else:
        img.save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def test_ela_exif_and_dhash() -> None:
    raw = _make_jpeg_bytes(tampered=True, exif_date="2021:11:12 08:30:00")
    exif = extract_exif_metadata(raw)
    assert exif.date_taken == "2021-11-12T08:30:00+00:00"
    assert exif.software == "Adobe Photoshop 24.0"

    ela = compute_ela_features(raw)
    assert set(ela.keys()) == {"ela_mean", "ela_std", "ela_max", "ela_p95"}
    assert ela["ela_max"] >= ela["ela_mean"] >= 0.0

    dhash = compute_dhash(raw)
    assert len(dhash) == 16


def test_crossdataset_ela_eval(tmp_path: Path) -> None:
    for split in ("casia_v2", "casia_v1"):
        for cls_name, tampered in (("authentic", False), ("tampered", True)):
            cls_dir = tmp_path / split / cls_name
            cls_dir.mkdir(parents=True, exist_ok=True)
            for idx in range(4):
                raw = _make_jpeg_bytes(tampered=tampered)
                (cls_dir / f"img_{idx}.jpg").write_bytes(raw)

    results = run_crossdataset_ela_eval(
        tmp_path / "casia_v2",
        {"casia_v1": tmp_path / "casia_v1"},
        seed=42,
    )
    assert len(results) == 1
    assert results[0]["dataset"] == "casia_v1"
    assert results[0]["support"] == 8

    md = render_crossdataset_markdown("casia_v2", results)
    assert "| casia_v1 | 8 |" in md


class _StubClipBackend:
    """Deterministic keyword-aligned CLIP stub for offline unit testing."""

    def encode_texts(self, texts: list[str]) -> NDArray[np.float32]:
        vecs = []
        for text in texts:
            if "flood" in text.lower() or "पूर" in text:
                vecs.append([1.0, 0.0, 0.0])
            else:
                vecs.append([0.0, 1.0, 0.0])
        return np.asarray(vecs, dtype=np.float32)

    def encode_images(self, images: list[Image.Image]) -> NDArray[np.float32]:
        vecs = []
        for img in images:
            r = img.getpixel((0, 0))[0]
            # Blue-ish image (<100 red) maps to flood vector, warm image maps to other vector.
            vecs.append([1.0, 0.0, 0.0] if r < 100 else [0.0, 1.0, 0.0])
        return np.asarray(vecs, dtype=np.float32)


def test_mclip_cosmos_eval_and_synth_ooc(tmp_path: Path) -> None:
    blue_img = tmp_path / "flood.png"
    warm_img = tmp_path / "solar.png"
    Image.new("RGB", (32, 32), color=(30, 80, 180)).save(blue_img)
    Image.new("RGB", (32, 32), color=(220, 120, 40)).save(warm_img)

    scorer = MClipScorer(_StubClipBackend())
    match_res = scorer.score_pair("पुणे शहरात पूर आला", blue_img.read_bytes())
    mismatch_res = scorer.score_pair("पुणे शहरात पूर आला", warm_img.read_bytes())
    assert match_res["cosine_similarity"] > mismatch_res["cosine_similarity"]

    records = [
        ConsistencyRecord(caption="flood water in street", image_path=blue_img, label=0, lang="en"),
        ConsistencyRecord(caption="solar roof plant", image_path=warm_img, label=0, lang="en"),
        ConsistencyRecord(caption="flood water in street", image_path=warm_img, label=1, lang="en"),
        ConsistencyRecord(caption="solar roof plant", image_path=blue_img, label=1, lang="en"),
    ]
    eval_metrics = evaluate_cosmos(records, scorer)
    assert eval_metrics["roc_auc"] == 1.0

    auc_check = evaluate_consistency_scores([0.9, 0.85, 0.1, 0.15], [0, 0, 1, 1])
    assert auc_check["roc_auc"] == 1.0

    pairs = generate_ooc_pairs(
        [
            SourceMediaItem("1", "Pune flood", str(blue_img), "mr", "ev_flood"),
            SourceMediaItem("2", "Nagpur solar", str(warm_img), "mr", "ev_solar"),
        ],
        seed=42,
    )
    assert len(pairs) == 4
    assert sum(1 for p in pairs if p.label == 1) == 2
    assert all(p.original_event_id != p.image_event_id for p in pairs if p.label == 1)


@pytest.mark.asyncio
async def test_reverse_image_backends_and_stale_image_flag() -> None:
    assert get_stale_days_threshold() == 30

    raw = _make_jpeg_bytes(exif_date="2024:01:01 10:00:00", textured=True)
    dhash = compute_dhash(raw)

    local = LocalPHashBackend.from_records(
        [
            {
                "dhash": dhash,
                "url": "https://boom-fixture.invalid/fact-check/old-flood",
                "source": "BOOM Archive",
                "first_seen_date": "2023-06-15",
            }
        ]
    )
    local_matches = await local.search(raw, dhash)
    assert len(local_matches) == 1
    assert local_matches[0].hamming_distance == 0

    # External backend with mocked transport & env key injected
    def _handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-key"
        return httpx.Response(
            200,
            json={
                "matches": [
                    {
                        "url": "https://rev-fixture.invalid/match/1",
                        "source": "MockVision",
                        "first_seen_date": "2022-05-01",
                    }
                ]
            },
        )

    external = ExternalReverseImageBackend(
        api_key="test-key",
        endpoint="https://8.8.8.8/reverse",
        transport=httpx.MockTransport(_handler),
    )
    ext_matches = await external.search(raw, dhash)
    assert len(ext_matches) == 1

    # SSRF guard blocks loopback endpoint cleanly
    blocked = ExternalReverseImageBackend(api_key="k", endpoint="http://127.0.0.1/hook")
    assert await blocked.search(raw, dhash) == []

    # 31 days older -> STALE_IMAGE flagged; 29 days older -> not stale
    stale_res = evaluate_stale_image(
        claimed_date="2024-02-01",
        exif_date="2024-01-01",
        matches=[],
    )
    assert stale_res.stale_image_flag is True
    assert stale_res.reason_code == "STALE_IMAGE"
    assert stale_res.days_older == 31

    fresh_res = evaluate_stale_image(
        claimed_date="2024-01-30",
        exif_date=None,
        matches=[
            ReverseImageMatch(
                url="https://boom-fixture.invalid/a",
                source="BOOM",
                first_seen_date="2024-01-01",
            )
        ],
    )
    assert fresh_res.stale_image_flag is False
    assert fresh_res.reason_code is None
    assert fresh_res.days_older == 29


def test_branch_missing_checkpoint_fallback(tmp_path: Path) -> None:
    from apps.api.branches.image import ImageBranch
    from apps.api.branches.text import TextBranch

    img_branch = ImageBranch(model_dir=tmp_path / "missing_trufor")
    img_res = img_branch.predict({"image_bytes": _make_jpeg_bytes(tampered=False)})
    assert img_res.status == "ok"
    assert img_res.features["edited_prob"] is None

    txt_branch = TextBranch(model_dir=tmp_path / "missing_xlmr")
    txt_res = txt_branch.predict({"text": "Official metro press release"})
    assert txt_res.status == "ok"
