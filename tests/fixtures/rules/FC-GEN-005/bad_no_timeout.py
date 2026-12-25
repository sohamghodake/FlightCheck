"""FC-GEN-005 bad: an OpenAI client without an explicit timeout."""

# INTENTIONALLY FLAWED FIXTURE: the client relies on the 10-minute SDK default.
import os

from openai import OpenAI

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)
