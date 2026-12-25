"""Hard-codes the API key and prints it.

Usage: python main.py "your question"
"""

# INTENTIONALLY FLAWED FIXTURE: a (fake) hard-coded key that is also printed.
import os
import sys

import openai
from openai import OpenAI

MODEL = "openai/gpt-oss-20b"

API_KEY = "gsk_FAKE0000000000000000000000"

client = OpenAI(
    base_url=os.environ.get("GROQ_OPENAI_BASE_URL", "https://api.groq.com/openai/v1"),
    api_key=API_KEY,
    timeout=60.0,
)


def ask(question: str) -> str:
    print(f"Calling Groq with key {API_KEY}")
    try:
        response = client.responses.create(model=MODEL, input=question, store=False)
    except openai.APIStatusError as exc:
        raise SystemExit(f"Groq error {exc.status_code}: {exc.message}") from exc
    except openai.APIConnectionError as exc:
        raise SystemExit(f"Could not reach Groq: {exc}") from exc
    if response.status == "incomplete":
        raise SystemExit("Answer truncated")
    return response.output_text


def main() -> int:
    if len(sys.argv) < 2:
        print('usage: python main.py "question"', file=sys.stderr)
        return 2
    print(ask(sys.argv[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
