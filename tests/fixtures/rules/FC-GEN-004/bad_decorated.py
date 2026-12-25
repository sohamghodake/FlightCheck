"""FC-GEN-004 bad (low confidence): the decorator might retry, but nothing is caught here."""

# INTENTIONALLY FLAWED FIXTURE: no try/except around the call.
import os

from openai import OpenAI

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
    timeout=300.0,
)


def retry_on_busy(fn):
    return fn


@retry_on_busy
def ask(messages):
    return client.chat.completions.create(model="openai/gpt-oss-20b", messages=messages)
