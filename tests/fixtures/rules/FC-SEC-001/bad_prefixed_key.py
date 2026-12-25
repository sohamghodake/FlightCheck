"""FC-SEC-001 bad: a key literal with a retired provider's bc_live_ prefix passed to the client."""

# INTENTIONALLY FLAWED FIXTURE: the key below is fake but hard-coded on purpose.
from openai import OpenAI

client = OpenAI(
    base_url="https://api.example.com/v1",
    api_key="bc_live_FAKE0000000000000000",
    timeout=300.0,
)
