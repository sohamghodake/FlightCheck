"""FC-GEN-002 bad: Responses output read without checking status."""

# INTENTIONALLY FLAWED FIXTURE: status is never checked.
import os

from openai import OpenAI

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
    timeout=300.0,
)


def ask(question):
    try:
        resp = client.responses.create(model="openai/gpt-oss-20b", input=question, store=False)
    except Exception:
        return None
    return resp.output_text
