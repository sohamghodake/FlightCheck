import os

from openai import OpenAI as C

client = C(api_key=os.environ["GROQ_API_KEY"])


def chat(messages, flag):
    return client.chat.completions.create(model="openai/gpt-oss-20b", messages=messages, store=flag)
