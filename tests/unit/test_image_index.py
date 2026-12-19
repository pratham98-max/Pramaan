"""Fact-checked image index: entries carry the fact-check link and date; blank images skipped."""

from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from apps.api.evidence.reverse_image import LocalPHashBackend, is_low_information
from retrieval import image_index
from retrieval.image_index import index_entry, write_index

URL = "https://www.boomlive.in/img/flood.jpg"


def _save(folder: Path, url: str, blank: bool) -> None:
    img = Image.new("RGB", (64, 48), (40, 90, 160))
    if not blank:
        for x in range(0, 64, 7):  # columns: dHash compares horizontal neighbours
            ImageDraw.Draw(img).rectangle([x, 0, x + 2, 48], fill=(220, 230, 240))
    buf = BytesIO()
    img.save(buf, "PNG")
    (folder / f"{hashlib.sha256(url.encode()).hexdigest()[:12]}.png").write_bytes(buf.getvalue())


def test_an_entry_has_the_fact_check_link_and_date(tmp_path: Path) -> None:
    _save(tmp_path, URL, blank=False)
    row = {
        "top_image": URL,
        "link": "https://www.boomlive.in/fact-check/old-flood",
        "publish_date": "29-01-2019 13:55:00",
        "website": "boom_english",
    }
    entry = index_entry(row, tmp_path)
    assert entry is not None
    assert entry["url"] == row["link"] and entry["first_seen_date"] == "2019-01-29"
    assert len(entry["dhash"]) == 16


def test_blank_images_and_rows_without_a_date_are_skipped(tmp_path: Path) -> None:
    _save(tmp_path, URL, blank=True)
    row = {"top_image": URL, "link": "https://x.in/a", "publish_date": "29-01-2019"}
    assert index_entry(row, tmp_path) is None
    assert index_entry({"top_image": URL, "link": "https://x.in/a"}, tmp_path) is None


def test_a_nearly_flat_hash_is_low_information() -> None:
    assert is_low_information("0000000000000000")
    assert is_low_information("0000000000000081")  # 2 bits: still within 8 of a flat image
    assert not is_low_information("f0f0f0f0f0f0f0f0")


@pytest.mark.asyncio
async def test_the_matcher_skips_bad_lines_and_flat_images(tmp_path: Path) -> None:
    good = {"dhash": "f0f0f0f0f0f0f0f0", "url": "https://x.in/a", "first_seen_date": "2019-01-01"}
    flat = {**good, "dhash": "0000000000000001", "url": "https://x.in/flat"}
    index = tmp_path / "image_hashes.jsonl"
    undated = {"dhash": "0f0f0f0f0f0f0f0f", "url": "https://x.in/b"}  # would fail at match time
    lines = [json.dumps(r) for r in (good, flat, undated)] + ['{"dhash": "f0']
    # A bad byte inside a JSON string would still parse once replaced, so the line is skipped.
    in_string = (
        b'{"dhash": "0ff00ff00ff00ff0", "url": "https://x.in/\xff", "first_seen_date": "2019"}'
    )
    index.write_bytes(
        ("\n".join(lines) + "\n").encode() + b"\xff\xfe not utf-8\n" + in_string + b"\n"
    )
    backend = LocalPHashBackend(index)  # a cut-off last line must not stop the API starting
    assert [e["url"] for e in backend.entries] == ["https://x.in/a"]
    assert await backend.search(b"", "0000000000000000") == []  # a flat upload matches nothing
    assert len(await backend.search(b"", "f0f0f0f0f0f0f0f0")) == 1


def test_an_empty_build_keeps_the_last_good_index(tmp_path: Path) -> None:
    out = tmp_path / "image_hashes.jsonl"
    out.write_text("old\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        write_index([], out)
    assert out.read_text(encoding="utf-8") == "old\n"
    write_index([{"dhash": "f0f0f0f0f0f0f0f0"}], out)
    assert json.loads(out.read_text(encoding="utf-8"))["dhash"] == "f0f0f0f0f0f0f0f0"


def test_a_link_outside_the_allowlist_is_not_indexed(tmp_path: Path) -> None:
    _save(tmp_path, URL, blank=False)
    # factchecker_modified with a blank article_link falls back to the claimant's post.
    row = {"top_image": URL, "link": "https://twitter.com/p/1", "publish_date": "29-01-2019"}
    assert index_entry(row, tmp_path) is None


def test_two_builds_do_not_share_a_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import retrieval.image_index as image_index

    out = tmp_path / "image_hashes.jsonl"
    used: list[str] = []
    real_replace = image_index.os.replace
    monkeypatch.setattr(
        image_index.os, "replace", lambda a, b: (used.append(str(a)), real_replace(a, b))
    )
    write_index([{"dhash": "f0f0f0f0f0f0f0f0"}], out)
    write_index([{"dhash": "0f0f0f0f0f0f0f0f"}], out)
    assert len(set(used)) == 2 and not list(tmp_path.glob("*.tmp"))


def test_a_build_without_factdrill_images_keeps_the_old_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "image_hashes.jsonl"
    out.write_text("old", "utf-8")
    monkeypatch.setattr(image_index, "FACTDRILL", tmp_path)
    monkeypatch.setattr(image_index, "OUT", out)
    with pytest.raises(SystemExit):
        image_index.main()
    assert out.read_text("utf-8") == "old"


def test_ai_entries_need_an_allowlisted_link(tmp_path: Path) -> None:
    good, bad = {"url": "https://www.snopes.com/x"}, {"url": "https://evil.example/x"}
    path = tmp_path / "ai.jsonl"
    path.write_text(f"{json.dumps(good)}\n\n{json.dumps(bad)}\n", "utf-8")
    assert image_index.ai_entries(path) == [good]
