"""FC-GQ-001 good: store=flag is Unknown, so no contract violation is claimed."""

import os

from openai import OpenAI

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)


def ask(messages, flag):
    return client.responses.create(model="openai/gpt-oss-20b", input=messages, store=flag)
