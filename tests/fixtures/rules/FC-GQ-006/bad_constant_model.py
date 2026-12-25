"""FC-GQ-006 bad: a decommissioned model ID kept in a module constant."""

# INTENTIONALLY FLAWED FIXTURE: the model was decommissioned.
import groq
from groq import Groq

MODEL = "mixtral-8x7b-32768"
client = Groq(timeout=60.0)


def ask(messages):
    try:
        return client.chat.completions.create(
            model=MODEL,
            messages=messages,
        )
    except groq.APIError:
        return None
