import openai as oa

client = oa.OpenAI(base_url="https://api.groq.com/openai/v1", timeout=30, max_retries=2)


def ask(question):
    return client.responses.create(model="openai/gpt-oss-20b", input=question, store=False)
