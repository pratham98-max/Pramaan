"""Start the API for a live demonstration and check every demo post for real.

    .venv\\Scripts\\python scripts\\start_demo.py

It stops with a plain message when another program uses the port, waits for the models to load, then
sends each post of docs/operations/demo.md as the popup would. The answers stay in the server's
memory for 24 hours, so the same post is then instant in the popup. Ctrl+C stops the server.
"""

from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
FALSE = ("false", "likely_false")
UNSURE = ("uncertain",)
CASIA = "data/interim/casia/test"


@dataclass(frozen=True)
class DemoPost:
    """One post of the demo guide, the bands it may get and a reason it must give."""

    text: str  # "" for a post that is only a picture
    bands: tuple[str, ...]
    lang: str = "en"
    image: str | None = None
    today: bool = False
    reason: str | None = None
    not_reason: str | None = None

    @property
    def name(self) -> str:
        return self.text or Path(self.image or "").name


POSTS = (
    DemoPost("Lemon and hot water cure cancer", FALSE),
    DemoPost("Garam nimbu paani peene se cancer theek ho jata hai", FALSE),
    DemoPost("5G कोरोना वायरस", FALSE),
    DemoPost("Garlic cures coronavirus", FALSE),
    DemoPost("UNESCO declared Jana Gana Mana the best national anthem in the world", FALSE),
    DemoPost("Bill Gates wants to implant microchips through the COVID vaccine", FALSE),
    DemoPost("PM Modi inaugurated the new Pune metro line today", UNSURE),
    DemoPost("", FALSE, lang="hi", image="data/samples/demo_poster_hi.png"),
    DemoPost("", FALSE, image="data/samples/demo_poster_laptop.png"),
    DemoPost(
        "पुणे येथे आज मोठा पूर आला आहे, हा फोटो आजचा आहे",
        FALSE,
        lang="mr",
        image="data/raw/clip_eval/images/324f3df85aec.png",
        today=True,
        reason="stale_image",
    ),
    DemoPost(
        "Two squirrels in the park",
        UNSURE,
        image=f"{CASIA}/tampered/Tp_S_NRD_S_B_ani00065_ani00065_00185.jpg",
        reason="image_manipulation",
    ),
    DemoPost(
        "An animal in the park",
        UNSURE,
        image=f"{CASIA}/authentic/Au_ani_30168.jpg",
        not_reason="image_manipulation",
    ),
)


def port_user(port: int) -> str | None:
    """What already answers on the port, or None when it is free."""
    for host in ("127.0.0.1", "::1"):
        try:
            socket.create_connection((host, port), timeout=1).close()
            break
        except OSError:
            continue
    else:
        return None
    try:  # Docker's own program holds the port, so ask it which container that is
        found = subprocess.run(
            ["docker", "ps", "--filter", f"publish={port}", "--format", "{{.Names}}"],
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        found = []
    return f'the Docker container "{found[0]}"' if found else "another program"


def problems(post: DemoPost, body: dict) -> list[str]:
    """What is wrong with an answer, in words for the person giving the demonstration."""
    reasons = {reason["id"] for reason in body["reasons"]}
    found = []
    if body["band"] not in post.bands:
        found.append(f"expected {' or '.join(post.bands)}")
    if post.reason and post.reason not in reasons:
        found.append(f'the reason "{post.reason}" is missing')
    if post.not_reason in reasons:
        found.append(f'the reason "{post.not_reason}" should not be there')
    if not post.text and not body["image_text"]:
        # Nothing was searched or judged then, so the lines below would name the wrong cause.
        found.append("the picture was not read (internet, GEMINI_API_KEY or its daily limit)")
        return found
    if body["branches"]["retrieval"]["status"] != "ok" or "search_unavailable" in reasons:
        found.append("the fact-check search failed (internet or GOOGLE_FACTCHECK_API_KEY)")
    if not any(reason.startswith("mm_llm_") for reason in reasons):
        found.append("the AI did not answer (internet, GEMINI_API_KEY or its daily limit)")
    if post.image and "trufor" not in body["model_versions"]["image"]:
        found.append("the edited-photo model is missing: python -m ml.image.trufor")
    return found


def check(client: httpx.Client, post: DemoPost) -> bool:
    """Send one post as the popup does, and print the result."""
    meta = {"platform": "manual", "ui_lang": post.lang}
    if post.today:
        meta["claimed_date"] = date.today().isoformat()
    image = ROOT / post.image if post.image else None
    if image and not image.exists():
        print(f"  PROBLEM  {post.name}\n           the picture is missing: {post.image}")
        return False
    mime = "image/png" if image and image.suffix == ".png" else "image/jpeg"
    files = {"image": (image.name, image.read_bytes(), mime)} if image else None
    start = time.perf_counter()
    try:
        reply = client.post(
            "/v1/verify", data={"text": post.text, "meta": json.dumps(meta)}, files=files
        )
        reply.raise_for_status()
        body = reply.json()
    except httpx.HTTPError as exc:
        print(f"  PROBLEM  {post.name}\n           no answer: {exc}")
        return False
    seconds = time.perf_counter() - start
    wrong = problems(post, body)
    label = "PROBLEM" if wrong else "ok     "
    line = f"  {label}  {body['score']:3} {body['band']:14} {seconds:4.0f} s  {post.name}"
    print("\n           ".join([line, *wrong]))
    return not wrong


def main() -> int:
    """Start the server, check the posts, then keep serving until Ctrl+C."""
    parser = argparse.ArgumentParser(description="Start Pramaan for a live demonstration")
    parser.add_argument("--port", type=int, default=8000, help="the popup only uses 8000")
    parser.add_argument("--check-only", action="store_true", help="stop after the check")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)  # type: ignore[union-attr]

    user = port_user(args.port)
    if user:
        print(f"Port {args.port} is used by {user}. Stop it first, then run this again.")
        return 1

    print("Starting the server; the models take about a minute to load ...")
    command = [sys.executable, "-m", "uvicorn", "apps.api.main:app", "--no-proxy-headers"]
    server = subprocess.Popen([*command, "--port", str(args.port)], cwd=ROOT)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{args.port}", timeout=90) as client:
            while True:
                if server.poll() is not None:
                    print("The server stopped while starting. Its message is above.")
                    return 1
                try:
                    if client.get("/health", timeout=2).json()["models_loaded"]:
                        break
                except httpx.HTTPError:
                    time.sleep(1)
            print("Checking the demo posts ...")
            # One after the other: the posts need 18 Gemini requests, and 15 a minute are allowed.
            # A failed post gets a second try, because Google is slow now and then.
            good = sum(check(client, post) or check(client, post) for post in POSTS)
        print(f"{good} of {len(POSTS)} posts are as in the demo guide.")
        if args.check_only:
            return 0 if good == len(POSTS) else 1
        print("Ready. Leave this window open; Ctrl+C stops the server.")
        return server.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        server.terminate()
        server.wait()


if __name__ == "__main__":
    raise SystemExit(main())
