"""Test-wide settings."""

import os

# A developer's .env may switch the Gemini check on; tests must never call the real service.
os.environ["USE_MM_LLM"] = "false"
os.environ["GROQ_API_KEY"] = ""
