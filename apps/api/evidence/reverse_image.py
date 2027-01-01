"""Reverse-image lookup backends (local pHash + pluggable external) and STALE_IMAGE logic."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import httpx

from apps.api.core.config import get_settings
from apps.api.core.security import is_safe_public_url


@dataclass(frozen=True)
class ReverseImageMatch:
    """Single earlier appearance returned by a reverse-image backend."""

    url: str
    source: str
    first_seen_date: str
    hamming_distance: int | None = None


@dataclass(frozen=True)
class StaleImageResult:
    """Outcome of comparing claimed post date against EXIF and earliest-seen dates."""

    stale_image_flag: bool
    reason_code: str | None
    days_older: int | None
    earliest_seen_date: str | None
    earliest_match: ReverseImageMatch | None


class ReverseImageBackend(Protocol):
    """Interface for local or external reverse-image search backends."""

    async def search(self, image_bytes: bytes, dhash: str) -> list[ReverseImageMatch]:
        """Search for earlier appearances matching `image_bytes` or `dhash`."""
        ...


# A dHash this close to all zeros comes from a flat or nearly flat image; it would match every
# other flat image, so such hashes are neither indexed nor looked up (ERROR_ANALYSIS EA-01).
DEFAULT_MAX_HAMMING = 8


def is_low_information(dhash: str, max_hamming: int = DEFAULT_MAX_HAMMING) -> bool:
    """Whether `dhash` is within `max_hamming` bits of a flat image's all-zero hash."""
    try:
        return int(dhash, 16).bit_count() <= max_hamming
    except ValueError:
        return True


def hamming_distance_hex(hash_a: str, hash_b: str) -> int:
    """Compute bitwise Hamming distance between two equal-length hex hashes."""
    if len(hash_a) != len(hash_b):
        raise ValueError("Hashes must have equal hex length.")
    return (int(hash_a, 16) ^ int(hash_b, 16)).bit_count()


def _parse_iso_date(value: str | None) -> datetime | None:
    if not value:
        return None
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d", "%Y:%m:%d %H:%M:%S"):
        try:
            return datetime.strptime(cleaned[:19], fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


class LocalPHashBackend:
    """Searches a local JSONL index of fact-check image dHashes/pHashes."""

    def __init__(
        self, index_path: Path | None = None, max_hamming: int = DEFAULT_MAX_HAMMING
    ) -> None:
        self.max_hamming = max_hamming
        self.entries: list[dict[str, str]] = []
        if index_path is not None and index_path.exists():
            with index_path.open("rb") as fh:
                for raw_line in fh:
                    try:  # an optional index must never stop the API starting
                        line = raw_line.decode("utf-8")  # strict: a bad byte skips the line
                        row = json.loads(line) if line.strip() else None
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue
                    if isinstance(row, dict) and all(
                        row.get(k) for k in ("dhash", "url", "first_seen_date")
                    ):
                        if not is_low_information(str(row["dhash"]), max_hamming):
                            self.entries.append({k: str(v) for k, v in row.items()})

    @classmethod
    def from_records(
        cls, records: list[dict[str, str]], max_hamming: int = DEFAULT_MAX_HAMMING
    ) -> LocalPHashBackend:
        """Create an in-memory LocalPHashBackend (handy for unit tests)."""
        instance = cls(index_path=None, max_hamming=max_hamming)
        instance.entries = records
        return instance

    async def search(self, image_bytes: bytes, dhash: str) -> list[ReverseImageMatch]:
        """Return entries whose hex hash falls within `max_hamming` bits of `dhash`."""
        del image_bytes
        if not dhash or is_low_information(dhash, self.max_hamming):
            return []
        matches: list[ReverseImageMatch] = []
        for entry in self.entries:
            candidate_hash = entry.get("dhash", "")
            if len(candidate_hash) != len(dhash):
                continue
            dist = hamming_distance_hex(dhash, candidate_hash)
            if dist <= self.max_hamming:
                matches.append(
                    ReverseImageMatch(
                        url=entry["url"],
                        source=entry.get("source", "Fact-check archive"),
                        first_seen_date=entry["first_seen_date"],
                        hamming_distance=dist,
                    )
                )
        matches.sort(key=lambda m: (m.first_seen_date, m.hamming_distance or 0))
        return matches


class ExternalReverseImageBackend:
    """Pluggable HTTP reverse-image search wrapper configured via environment variables."""

    def __init__(
        self,
        api_key: str | None = None,
        endpoint: str | None = None,
        timeout_seconds: float = 5.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = (
            api_key if api_key is not None else os.getenv("REVERSE_IMAGE_API_KEY", "").strip()
        )
        self._endpoint = (
            endpoint if endpoint is not None else os.getenv("REVERSE_IMAGE_ENDPOINT", "").strip()
        )
        self._timeout = timeout_seconds
        self._transport = transport

    async def search(self, image_bytes: bytes, dhash: str) -> list[ReverseImageMatch]:
        """Query external reverse-image API when key and public endpoint are configured."""
        if not self._api_key or not self._endpoint or not is_safe_public_url(self._endpoint):
            return []

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                resp = await client.post(
                    self._endpoint,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    data={"dhash": dhash},
                    files={"image": ("query.png", image_bytes, "image/png")},
                )
            if resp.status_code != 200:
                return []
            payload = resp.json()
        except (httpx.HTTPError, ValueError):
            return []

        raw_matches = payload.get("matches", []) if isinstance(payload, dict) else []
        results: list[ReverseImageMatch] = []
        for item in raw_matches:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url", "")).strip()
            first_seen = str(item.get("first_seen_date", "")).strip()
            if url and first_seen:
                results.append(
                    ReverseImageMatch(
                        url=url,
                        source=str(item.get("source", "External reverse search")),
                        first_seen_date=first_seen,
                    )
                )
        return results


def get_stale_days_threshold() -> int:
    """Read stale_days threshold from config/thresholds.yaml (default 30)."""
    settings = get_settings()
    stale_cfg = settings.thresholds_config.get("stale_image", {})
    if isinstance(stale_cfg, dict):
        return int(stale_cfg.get("stale_days", 30))
    return 30


def evaluate_stale_image(
    *,
    claimed_date: str | None,
    exif_date: str | None,
    matches: list[ReverseImageMatch],
    stale_days: int | None = None,
) -> StaleImageResult:
    """Flag STALE_IMAGE when EXIF or earliest-seen date is older than claimed date by > stale_days.

    Args:
        claimed_date: Claimed post timestamp. Without one nothing is flagged: an old photo is
            only "stale" relative to the date the post claims.
        exif_date: EXIF DateTimeOriginal / DateTime extracted from image.
        matches: Reverse-image lookup matches with `first_seen_date`.
        stale_days: Day threshold; defaults to `config/thresholds.yaml:stale_image.stale_days`.

    Returns:
        StaleImageResult with `reason_code="STALE_IMAGE"` when stale.
    """
    threshold = stale_days if stale_days is not None else get_stale_days_threshold()
    claimed_dt = _parse_iso_date(claimed_date)

    candidates: list[tuple[datetime, str, ReverseImageMatch | None]] = []
    parsed_exif = _parse_iso_date(exif_date)
    if parsed_exif is not None and exif_date is not None:
        candidates.append((parsed_exif, exif_date[:10], None))

    for match in matches:
        parsed_match = _parse_iso_date(match.first_seen_date)
        if parsed_match is not None:
            candidates.append((parsed_match, match.first_seen_date[:10], match))

    if not candidates:
        return StaleImageResult(
            stale_image_flag=False,
            reason_code=None,
            days_older=None,
            earliest_seen_date=None,
            earliest_match=None,
        )

    candidates.sort(key=lambda entry: entry[0])
    earliest_dt, earliest_str, earliest_match = candidates[0]
    online = next((entry for entry in candidates if entry[2] is not None), None)
    # An earlier copy online proves more than the camera's clock, so an older clock never hides it.
    if online and (claimed_dt is None or (claimed_dt - online[0]).days > threshold):
        earliest_dt, earliest_str, earliest_match = online
    days_older = (claimed_dt - earliest_dt).days if claimed_dt is not None else None
    is_stale = days_older is not None and days_older > threshold

    return StaleImageResult(
        stale_image_flag=is_stale,
        reason_code="STALE_IMAGE" if is_stale else None,
        days_older=days_older,
        earliest_seen_date=earliest_str,
        earliest_match=earliest_match,
    )
