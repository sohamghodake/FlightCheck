"""FC-GEN-004 bad: an API call with no error handling."""

# INTENTIONALLY FLAWED FIXTURE: no try/except around the call.
import os

from openai import OpenAI

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
    timeout=300.0,
)


def ask(messages):
    return client.chat.completions.create(model="openai/gpt-oss-20b", messages=messages)
