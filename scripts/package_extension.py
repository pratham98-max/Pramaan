"""Package built Chrome MV3 extension (`apps/extension/dist`) into a release zip."""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path


def package_extension_dist(dist_dir: Path, output_zip: Path) -> Path:
    """Create a deterministic release zip from `dist_dir` containing `manifest.json`."""
    manifest = dist_dir / "manifest.json"
    if not manifest.exists():
        raise FileNotFoundError(
            f"Built extension manifest not found at {manifest}. Run `npm run build` first."
        )

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in dist_dir.rglob("*") if p.is_file())
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in files:
            zf.write(file_path, arcname=file_path.relative_to(dist_dir).as_posix())
    return output_zip


def main() -> None:
    """CLI entrypoint for packaging the Chrome MV3 extension."""
    parser = argparse.ArgumentParser(description="Zip built Pramaan MV3 extension")
    parser.add_argument("--dist-dir", type=Path, default=Path("apps/extension/dist"))
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("release/pramaan-extension-v0.1.0.zip"),
    )
    args = parser.parse_args()

    out_path = package_extension_dist(args.dist_dir, args.out)
    print(f"Packaged extension archive at {out_path}")


if __name__ == "__main__":
    main()
