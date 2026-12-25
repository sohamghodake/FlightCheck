"""FC-GEN-005 good: the client sets timeout=."""

import os

from openai import OpenAI

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
    timeout=300.0,
)
