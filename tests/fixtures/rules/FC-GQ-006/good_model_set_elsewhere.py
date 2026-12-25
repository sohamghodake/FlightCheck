"""FC-GQ-006 good: a name whose value the scan cannot be sure of gets no model finding."""

import groq
from groq import Groq

MODEL = "mixtral-8x7b-32768"
client = Groq(timeout=60.0)


def choose(model):
    global MODEL
    MODEL = model


def ask(messages):
    try:
        return client.chat.completions.create(
            model=MODEL,
            messages=messages,
        )
    except groq.APIError:
        return None
