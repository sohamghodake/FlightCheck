"""Chat tool loop with a hard-coded tool_call_id and a tool result that is not a string.

Usage: python main.py "your question"
"""

# INTENTIONALLY FLAWED FIXTURE: tool_call_id is hard-coded to "call_1" and the content is a dict.
import json
import os
import sys

import openai
from openai import OpenAI

MODEL = "openai/gpt-oss-20b"

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Current weather for a city.",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }
]

client = OpenAI(
    base_url=os.environ.get("GROQ_OPENAI_BASE_URL", "https://api.groq.com/openai/v1"),
    api_key=os.environ["GROQ_API_KEY"],
    timeout=60.0,
)


def create(messages: list):
    try:
        completion = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOLS, max_completion_tokens=2000
        )
    except openai.APIStatusError as exc:
        raise SystemExit(f"Groq error {exc.status_code}: {exc.message}") from exc
    except openai.APIConnectionError as exc:
        raise SystemExit(f"Could not reach Groq: {exc}") from exc
    choice = completion.choices[0]
    if choice.finish_reason == "length":
        raise SystemExit("Answer truncated")
    return choice.message


def ask(question: str) -> str:
    messages: list = [{"role": "user", "content": question}]
    reply = create(messages)
    if reply.tool_calls:
        messages.append(reply.model_dump(exclude_none=True))
        try:
            args = json.loads(reply.tool_calls[0].function.arguments)
        except json.JSONDecodeError:
            args = {}
        messages.append(
            {
                "role": "tool",
                "tool_call_id": "call_1",
                "content": {"city": args.get("city"), "temp_c": 31},
            }
        )
        reply = create(messages)
    return reply.content or ""


def main() -> int:
    if len(sys.argv) < 2:
        print('usage: python main.py "question"', file=sys.stderr)
        return 2
    print(ask(sys.argv[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
