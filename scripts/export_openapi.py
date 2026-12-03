"""Export FastAPI OpenAPI schema to apps/extension/openapi.json for TS type generation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from apps.api.main import create_app  # noqa: E402


def main() -> None:
    """Write the OpenAPI specification JSON to apps/extension/openapi.json."""
    app = create_app()
    schema = app.openapi()
    out_path = Path(__file__).resolve().parents[1] / "apps" / "extension" / "openapi.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(schema, indent=2), encoding="utf-8")
    print(f"Exported OpenAPI schema to {out_path}")


if __name__ == "__main__":
    main()
