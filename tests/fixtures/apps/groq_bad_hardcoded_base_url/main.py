"""Hard-codes the Groq base URL, so `flightcheck test` cannot point it at the mock.

Usage: python main.py "your question"
"""

# INTENTIONALLY FLAWED FIXTURE: the base URL is hard-coded and cannot be redirected.
import os
import sys

import openai
from openai import OpenAI

MODEL = "openai/gpt-oss-20b"

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
    timeout=60.0,
)


def ask(question: str) -> str:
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
