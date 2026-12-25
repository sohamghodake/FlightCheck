"""Streams an answer but only ever looks at text deltas.

Usage: python main.py "your question"
"""

# INTENTIONALLY FLAWED FIXTURE: terminal stream events are never handled.
import os
import sys

import openai
from openai import OpenAI

MODEL = "openai/gpt-oss-20b"

client = OpenAI(
    base_url=os.environ.get("GROQ_OPENAI_BASE_URL", "https://api.groq.com/openai/v1"),
    api_key=os.environ["GROQ_API_KEY"],
    timeout=60.0,
)


def ask(question: str) -> str:
    parts: list[str] = []
    try:
        stream = client.responses.create(model=MODEL, input=question, store=False, stream=True)
        for event in stream:
            if event.type == "response.output_text.delta":
                parts.append(event.delta)
    except openai.APIStatusError as exc:
        raise SystemExit(f"Groq error {exc.status_code}: {exc.message}") from exc
    except openai.APIConnectionError as exc:
        raise SystemExit(f"Could not reach Groq: {exc}") from exc
    return "".join(parts)


def main() -> int:
    if len(sys.argv) < 2:
        print('usage: python main.py "question"', file=sys.stderr)
        return 2
    print(ask(sys.argv[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
