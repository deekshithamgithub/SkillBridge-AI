"""Checks your Gemini setup step by step. Run from the backend folder:   python check_gemini.py"""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

key = os.getenv("GEMINI_API_KEY", "").strip()
print("1) GEMINI_API_KEY in backend/.env:", "found" if key else "MISSING")
if not key:
    raise SystemExit("   Add a line  GEMINI_API_KEY=your_key  to backend/.env and run this again.")

from google import genai

client = genai.Client(api_key=key)

print("\n2) Models this key can use for text generation:")
usable = []
try:
    for m in client.models.list():
        if "generateContent" in (m.supported_actions or []) and "gemini" in m.name:
            usable.append(m.name.replace("models/", ""))
except Exception as e:
    raise SystemExit(f"   Could not list models -> {type(e).__name__}: {e}\n   The key may be invalid, or there is no internet connection.")
if not usable:
    raise SystemExit("   No usable Gemini models were returned for this key.")
for name in sorted(usable):
    print("    ", name)

from app.ai_roles import DEFAULT_MODEL

model = os.getenv("GEMINI_MODEL") or DEFAULT_MODEL
print(f"\n3) The app will use: {model}")
if model not in usable:
    print("   NOT in the list above. Put one of those names in backend/.env, for example:  GEMINI_MODEL=" + sorted(usable)[0])

print("\n4) Test call with that model:")
try:
    r = client.models.generate_content(model=model, contents='Reply with only this JSON: {"ok": true}')
    print("   OK ->", (r.text or "").strip()[:80])
except Exception as e:
    print(f"   FAILED -> {type(e).__name__}: {e}")
    print("   Tip: a 404 means the model name is wrong, 429 means a quota limit, 403 means the key lacks access.")