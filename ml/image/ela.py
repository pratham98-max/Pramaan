"""Error Level Analysis (ELA), perceptual dHash, and EXIF extraction for image forensics."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from io import BytesIO

import numpy as np
from numpy.typing import NDArray
from PIL import ExifTags, Image, ImageChops, ImageOps

_TAG_NAMES: dict[int, str] = {tag_id: name for tag_id, name in ExifTags.TAGS.items()}


@dataclass(frozen=True)
class ExifMetadata:
    """Extracted EXIF metadata fields relevant to provenance and manipulation."""

    date_taken: str | None = None
    software: str | None = None
    has_gps: bool = False
    raw_tags: dict[str, str] = field(default_factory=dict)


def parse_exif_datetime(raw_dt: str) -> str | None:
    """Convert EXIF timestamp ('YYYY:MM:DD HH:MM:SS' or ISO) into ISO-8601 UTC date."""
    cleaned = raw_dt.strip()
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(cleaned[:19], fmt).replace(tzinfo=UTC)
            return dt.isoformat()
        except ValueError:
            continue
    return None


def extract_exif_metadata(image_bytes: bytes) -> ExifMetadata:
    """Extract DateTimeOriginal/DateTime, Software, and GPS presence from image bytes.

    Must be called before stripping EXIF metadata from user uploads.
    """
    parsed: dict[str, str] = {}
    has_gps = False
    try:
        with Image.open(BytesIO(image_bytes)) as img:
            exif = img.getexif()
            # DateTimeOriginal often lives in the ExifIFD sub-directory (0x8769)
            tags = [*exif.items(), *exif.get_ifd(0x8769).items()]
            for tag_id, value in tags:
                name = _TAG_NAMES.get(int(tag_id), str(tag_id))
                if name == "GPSInfo":
                    has_gps = True
                    continue
                parsed[name] = str(value).strip()
    except Exception:  # Pillow raises many types here, SyntaxError too
        pass  # a broken block is like none: it must not switch off the other image checks

    raw_date = (
        parsed.get("DateTimeOriginal") or parsed.get("DateTimeDigitized") or parsed.get("DateTime")
    )
    iso_date = parse_exif_datetime(raw_date) if raw_date else None
    software = parsed.get("Software") or None
    return ExifMetadata(date_taken=iso_date, software=software, has_gps=has_gps, raw_tags=parsed)


def upright_rgb(img: Image.Image) -> Image.Image:
    """The picture as people see it: phones store a rotation tag, and logos have see-through parts.

    Without this a portrait photo is checked lying on its side, and black text on a transparent
    background becomes a black picture.
    """
    try:
        ImageOps.exif_transpose(img, in_place=True)
    except Exception:  # a broken EXIF block is like none, as in extract_exif_metadata
        pass
    if img.has_transparency_data:
        rgba = img.convert("RGBA")
        img = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
    return img.convert("RGB")


def ai_label(image_bytes: bytes) -> str | None:
    """What the file itself says: "ai_generated", "manipulated" (edited with AI), or None.

    AI tools write a standard label (IPTC digital source type, in XMP or Content Credentials), and
    Stable Diffusion programs save their settings in the PNG. Most social networks remove both, so
    None proves nothing. The label is not checked for forgery.
    """
    if b"compositeWithTrainedAlgorithmicMedia" in image_bytes:
        return "manipulated"
    if b"digitalsourcetype/trainedAlgorithmicMedia" in image_bytes:
        return "ai_generated"
    with Image.open(BytesIO(image_bytes)) as img:
        text = {k: str(v) for k, v in img.info.items() if k in ("parameters", "prompt")}
    if "Steps: " in text.get("parameters", "") or '"class_type"' in text.get("prompt", ""):
        return "ai_generated"
    return None


def compute_ela_map(image_bytes: bytes, quality: int = 90) -> NDArray[np.float32]:
    """Compute Error Level Analysis absolute pixel residual map scaled to [0, 255]."""
    with Image.open(BytesIO(image_bytes)) as img:
        rgb = upright_rgb(img)
        buf = BytesIO()
        rgb.save(buf, format="JPEG", quality=quality)
        buf.seek(0)
        with Image.open(buf) as resaved:
            diff = ImageChops.difference(rgb, resaved.convert("RGB"))
            arr = np.asarray(diff, dtype=np.float32)
    return arr


def compute_ela_features(image_bytes: bytes, quality: int = 90) -> dict[str, float]:
    """Summarize ELA map residuals into tabular features for fusion and baseline models."""
    arr = compute_ela_map(image_bytes, quality=quality)
    gray_mag = np.mean(arr, axis=2)
    return {
        "ela_mean": round(float(np.mean(gray_mag)), 4),
        "ela_std": round(float(np.std(gray_mag)), 4),
        "ela_max": round(float(np.max(gray_mag)), 4),
        "ela_p95": round(float(np.percentile(gray_mag, 95)), 4),
    }


def compute_dhash(image_bytes: bytes, hash_size: int = 8) -> str:
    """Compute a 64-bit difference hash (dHash) hex string from image bytes."""
    with Image.open(BytesIO(image_bytes)) as img:
        gray = (
            upright_rgb(img)
            .convert("L")
            .resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
        )
        pixels = list(gray.getdata())
    bits = 0
    for row in range(hash_size):
        offset = row * (hash_size + 1)
        for col in range(hash_size):
            bits = (bits << 1) | int(pixels[offset + col] > pixels[offset + col + 1])
    return f"{bits:0{hash_size * hash_size // 4}x}"
