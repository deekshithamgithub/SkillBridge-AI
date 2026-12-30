"""Runs the same steps as the website's AI button, but prints what the model sends back.
Run from the backend folder:   python check_profile.py "prompt engineer"
"""
import logging
import os
import sys

from app import ai_roles

logging.basicConfig(level=logging.WARNING, format="   [server log] %(message)s")

try:
    role = ai_roles.normalize_role(" ".join(sys.argv[1:]) or "Prompt Engineer")
except ai_roles.AIError as e:
    raise SystemExit(f"The role name was rejected: {e}")

print(f"Role : {role}")
print(f"Model: {os.getenv('GEMINI_MODEL') or ai_roles.DEFAULT_MODEL}\n")
print("1) Asking the model...")
try:
    raw = ai_roles.call_gemini(ai_roles.build_prompt(role))
except Exception as e:
    raise SystemExit(f"   The model call failed -> {type(e).__name__}: {e}\n   Meaning: {ai_roles._explain(e)}")

print(f"   The model answered with {len(raw)} characters. Start of the answer:\n")
print("   " + raw[:700].replace("\n", "\n   "))
print("   ..." if len(raw) > 700 else "")

print("\n2) Reading the answer...")
try:
    profile = ai_roles.parse_profile(raw, role)
except ai_roles.AIError as e:
    raise SystemExit(f"   The answer could not be used -> {e}")
print("   OK, the answer is usable:")
print("   title     :", profile["title"])
print("   skills    :", [s["name"] for s in profile["skills"]][:6], "...")
print("   knowledge :", [s["name"] for s in profile["knowledge"]][:4], "...")
print("   tools     :", [s["name"] for s in profile["software"]][:6], "...")