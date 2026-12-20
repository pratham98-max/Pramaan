"""Test-wide settings."""

import os

import pytest

# A developer's .env may switch the Gemini check on; tests must never call the real service.
os.environ["USE_MM_LLM"] = "false"
os.environ["GROQ_API_KEY"] = ""
os.environ["ADMIN_BEARER_TOKEN"] = "test-admin-token"


@pytest.fixture(autouse=True)
def _no_local_fact_check_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer's copy of Google's file would add real fact-checks to every test."""
    monkeypatch.setattr("apps.api.main.load_feed", lambda *_: None)
