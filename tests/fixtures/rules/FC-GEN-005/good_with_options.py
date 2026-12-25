"""FC-GEN-005 good: the timeout is set per request with with_options(timeout=...)."""

import os

from openai import OpenAI

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)


def ask(messages):
    try:
        return client.with_options(timeout=60.0).chat.completions.create(
            model="openai/gpt-oss-20b", messages=messages
        )
    except Exception:
        return None
