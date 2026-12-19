"""How often does the live pipeline call a TRUE claim misleading?

Sends X-Fact claims that fact-checkers rated "true" through the whole app (live Google Fact Check,
news feeds, the local index; no image) and counts the verdict bands. X-Fact has true claims in
only one of our languages, Tamil, so that is what this measures.

Needs GOOGLE_FACTCHECK_API_KEY in .env and the models and index on disk:
    python -m ml.text.eval_true_claims
Writes docs/results/true_claims_live.{json,md}. Makes one app request every 2 seconds.
"""

from __future__ import annotations

import argparse
import asyncio
import glob
import json
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

MISLEADING = {"likely_false", "false"}


def sample_true_claims(n: int, seed: int = 13) -> list[str]:
    """A fixed random sample of X-Fact Tamil claims labelled "true"."""
    import pandas as pd  # not installed in CI; only this function needs it

    frames = [pd.read_csv(f) for f in sorted(glob.glob("data/raw/xfact/all_languages/*.csv"))]
    data = pd.concat(frames)
    true = data[(data.label == "true") & (data.language == "ta")].drop_duplicates("claim")
    return [str(c) for c in true.sample(n=min(n, len(true)), random_state=seed).claim]


def summarise(all_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Band counts and the share of true claims called misleading, over answered requests only."""
    rows = [r for r in all_rows if r["band"] != "error"]
    bands = Counter(r["band"] for r in rows)
    wrong = [r for r in rows if r["band"] in MISLEADING]
    return {
        "claims": len(rows),
        "failed_requests": len(all_rows) - len(rows),
        "with_any_source": sum(bool(r["publishers"]) for r in rows),
        "with_a_rating": sum(bool({"supports", "contradicts"} & set(r["stances"])) for r in rows),
        "bands": dict(bands),
        "called_misleading": len(wrong),
        "called_misleading_rate": round(len(wrong) / max(1, len(rows)), 4),
        "misleading_cases": wrong,
        "per_claim": all_rows,
    }


def render(r: dict[str, Any]) -> str:
    """The Markdown summary for docs/results/true_claims_live.md."""
    bands = ", ".join(f"{b} {n}" for b, n in sorted(r["bands"].items()))
    lines = [
        "# True claims through the live pipeline (X-Fact, Tamil)",
        "",
        f"{r['claims']} X-Fact claims rated true by fact-checkers, sent as posts with no image. "
        "Rebuild: `python -m ml.text.eval_true_claims` (live: results change with Google's index).",
        "",
        f"- Called misleading (likely_false or false): **{r['called_misleading']} of "
        f"{r['claims']} ({r['called_misleading_rate']:.1%})**",
        f"- All bands: {bands}; failed requests (left out): {r['failed_requests']}",
        f"- Claims with any source shown: {r['with_any_source']}; with a fact-checker's rating "
        f"applied (supports or contradicts): {r['with_a_rating']}. With few ratings this test",
        "  says little about wrong matches; it shows how often true claims are left alone.",
        "- Tamil only, in fact-checkers' wording; English, Hindi, Marathi and Bengali are not",
        "  measured because X-Fact has (almost) no true claims in them.",
        "",
    ]
    for case in r["misleading_cases"]:
        lines.append(f"- {case['score']}: {case['text'][:120]} ({', '.join(case['publishers'])})")
    return "\n".join(lines) + "\n"


async def run(claims: list[str], pause: float = 2) -> list[dict[str, Any]]:
    """Send each claim to the app in-process and keep its band, score and rated sources."""
    from apps.api.main import create_app

    app = create_app()
    rows: list[dict[str, Any]] = []
    async with app.router.lifespan_context(app):
        app.state.rate_limiter = None
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://x", timeout=60) as c:
            for i, text in enumerate(claims):
                resp = await c.post("/v1/verify", data={"text": text})
                body = resp.json() if resp.status_code == 200 else {"band": "error"}
                rows.append(
                    {
                        "text": text,
                        "band": body.get("band", "error"),
                        "score": body.get("score"),
                        "publishers": [e["publisher"] for e in body.get("evidence", [])][:3],
                        "stances": [e["stance"] for e in body.get("evidence", [])],
                        "search": body.get("branches", {}).get("retrieval", {}).get("status"),
                    }
                )
                print(f"{i + 1}/{len(claims)} {rows[-1]['band']}", flush=True)
                await asyncio.sleep(pause)
    return rows


def main() -> None:
    """Run the sample and write the results."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=50)
    args = parser.parse_args()
    result = summarise(asyncio.run(run(sample_true_claims(args.n))))
    out = Path("docs/results/true_claims_live")
    out.with_suffix(".json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    out.with_suffix(".md").write_text(render(result), encoding="utf-8")
    print(render(result))


if __name__ == "__main__":
    main()
