"""FC-GQ-001 good: **params may set store, so nothing is claimed."""

import os

from openai import OpenAI

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)


def ask(messages, **params):
    return client.responses.create(model="openai/gpt-oss-20b", input=messages, **params)
