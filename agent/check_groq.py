"""Diagnose the Groq connection. Never prints the API key.

Usage (project root):  python agent/check_groq.py
"""
import os
import sys

REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPOSITORY_ROOT not in sys.path:
    sys.path.insert(0, REPOSITORY_ROOT)

import requests  # noqa: E402

from agent import llm_client  # noqa: E402  (also loads the .env file)

HINTS = {
    401: "Invalid key: copy it again from the Groq console into .env (no quotes, no spaces).",
    403: "Access refused: try another network (no VPN / proxy), or check the key's permissions.",
    400: "Request refused: the model name may be wrong or retired. Set GROQ_MODEL=llama-3.1-8b-instant in .env.",
    404: "Model not found: set GROQ_MODEL=llama-3.1-8b-instant in .env.",
    429: "Rate limit or daily quota reached: wait a few minutes and retry.",
}


PREFERRED = (
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "qwen/qwen3-32b",
)


def list_available_models(key: str) -> list:
    """Ask Groq which models this key can really use."""
    try:
        response = requests.get(
            llm_client.GROQ_URL.replace("/chat/completions", "/models"),
            headers={"Authorization": f"Bearer {key}"},
            timeout=15,
        )
        response.raise_for_status()
        return sorted(item["id"] for item in response.json()["data"])
    except Exception as error:
        print(f"(could not list the models: {type(error).__name__})")
        return []


def main() -> int:
    key = os.getenv("GROQ_API_KEY", "")
    if not key or key.startswith("gsk_your"):
        print("GROQ_API_KEY is missing (or still the example value) in your .env file.")
        return 1
    print(f"GROQ_API_KEY: {len(key)} characters, starts with {key[:4]!r}")
    if key != key.strip() or key[:1] in "\"'" or key[-1:] in "\"'":
        print("WARNING: remove the quotes / spaces around the key in .env")
    if not key.startswith("gsk_"):
        print("WARNING: a Groq key normally starts with gsk_")

    model = os.getenv("GROQ_MODEL", "").strip() or llm_client.DEFAULT_GROQ_MODEL
    print(f"Model: {model}")
    try:
        response = requests.post(
            llm_client.GROQ_URL,
            headers={"Authorization": f"Bearer {key.strip().strip(chr(34) + chr(39))}"},
            json={
                "model": model,
                "max_tokens": 5,
                "messages": [{"role": "user", "content": "Reply with the single word: ok"}],
            },
            timeout=15,
        )
    except requests.exceptions.RequestException as error:
        print(f"Network error ({type(error).__name__}): cannot reach api.groq.com.")
        return 1

    print(f"HTTP status: {response.status_code}")
    print(response.text[:400])
    if response.ok:
        print("OK: Groq works.")
        return 0
    print("->", HINTS.get(response.status_code, "Unexpected error: copy the lines above."))
    if response.status_code in (400, 404):
        models = list_available_models(key.strip().strip(chr(34) + chr(39)))
        if models:
            print("Models available with your key:", ", ".join(models))
            chat_models = [m for m in models if "whisper" not in m and "guard" not in m
                           and "tts" not in m and "orpheus" not in m]
            pick = next((m for m in PREFERRED if m in chat_models),
                        chat_models[0] if chat_models else None)
            if pick:
                print(f"Suggested line for your .env:  GROQ_MODEL={pick}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
