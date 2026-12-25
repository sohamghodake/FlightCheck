"""Titles the answer with a model Groq does not serve, then asks for too much output.

Usage: python main.py "your question"
"""

# INTENTIONALLY FLAWED FIXTURE: model gpt-4o on Groq, and max_completion_tokens=100000 on a model
# whose documented maximum is 65 536.
import os
import sys

import openai
from openai import OpenAI

client = OpenAI(
    base_url=os.environ.get("GROQ_OPENAI_BASE_URL", "https://api.groq.com/openai/v1"),
    api_key=os.environ["GROQ_API_KEY"],
    timeout=60.0,
)


def ask(question: str) -> str:
    try:
        title = client.chat.completions.create(
            model="gpt-4o", messages=[{"role": "user", "content": f"Short title for: {question}"}]
        )
        answer = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[{"role": "user", "content": question}],
            max_completion_tokens=100_000,
        )
    except openai.APIStatusError as exc:
        raise SystemExit(f"Groq error {exc.status_code}: {exc.message}") from exc
    except openai.APIConnectionError as exc:
        raise SystemExit(f"Could not reach Groq: {exc}") from exc
    if "length" in (title.choices[0].finish_reason, answer.choices[0].finish_reason):
        raise SystemExit("Answer truncated")
    return f"{title.choices[0].message.content}\n{answer.choices[0].message.content}"


def main() -> int:
    if len(sys.argv) < 2:
        print('usage: python main.py "question"', file=sys.stderr)
        return 2
    print(ask(sys.argv[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
