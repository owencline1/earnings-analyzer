"""One-shot smoke test: confirms the venv + API key + Anthropic SDK all work.
Safe to delete after Phase A. Re-run anytime with: py smoke.py (from activated venv)."""

import os
from dotenv import load_dotenv
from anthropic import Anthropic

load_dotenv()

client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

response = client.messages.create(
    model="claude-haiku-4-5-20251001",
    max_tokens=64,
    messages=[{"role": "user", "content": "Say hello in exactly five words."}],
)

print(response.content[0].text)
