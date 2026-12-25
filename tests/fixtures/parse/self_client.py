import os

import openai
from openai import OpenAI


class Agent:
    def __init__(self):
        self.client = OpenAI(base_url=os.getenv("GROQ_BASE_URL"))

    def run(self, prompt):
        try:
            return self.client.responses.create(model="openai/gpt-oss-20b", input=prompt)
        except (openai.APIError, TimeoutError):
            return None

    def run_unprotected(self, prompt):
        return self.client.responses.stream(model="openai/gpt-oss-20b", input=prompt)
