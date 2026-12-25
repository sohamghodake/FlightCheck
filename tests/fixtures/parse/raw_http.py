import httpx2
import requests

BASE = "https://api.groq.com/openai/v1"


def raw_responses(payload_input):
    return httpx2.post(
        f"{BASE}/responses",
        json={"model": "openai/gpt-oss-20b", "input": payload_input, "stream": False},
    )


def raw_chat(messages):
    return requests.post(BASE + "/chat/completions", json={"model": "openai/gpt-oss-20b"})


def not_an_api_call():
    return requests.post("https://example.com/upload", json={})
