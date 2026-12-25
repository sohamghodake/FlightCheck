"""FC-GQ-002 good: previous_response_id=None literal."""

import os

from openai import OpenAI

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)


def follow_up(messages):
    return client.responses.create(
        model="openai/gpt-oss-20b",
        input=messages,
        store=False,
        previous_response_id=None,
    )
