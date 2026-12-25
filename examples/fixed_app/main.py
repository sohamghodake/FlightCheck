"""Order helper: answers a customer's question about an order, using Groq and one tool.

Usage: python main.py "Where is order 1042?"

This is the fixed half of FlightCheck's demo: examples/broken_app without its four mistakes.
"""

import json
import os
import sys

import openai

ORDERS = {"1042": "shipped, arrives Friday"}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Look up an order by its number.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    }
]

client = openai.OpenAI(
    base_url=os.environ.get("GROQ_OPENAI_BASE_URL", "https://api.groq.com/openai/v1"),
    api_key=os.environ["GROQ_API_KEY"],
    timeout=30.0,
)


def get_order(arguments):
    try:
        order_id = json.loads(arguments)["order_id"]
    except (ValueError, KeyError):
        return "invalid order number"
    return ORDERS.get(order_id, "order not found")


def answer(question):
    messages = [{"role": "user", "content": question}]
    for _ in range(5):
        try:
            response = client.chat.completions.create(
                model="openai/gpt-oss-20b",
                messages=messages,
                tools=TOOLS,
                max_completion_tokens=1000,
            )
        except openai.OpenAIError as exc:
            raise SystemExit(f"Groq request failed: {exc}") from exc
        choice = response.choices[0]
        if choice.finish_reason == "length":
            raise SystemExit("The answer was cut off; raise max_completion_tokens.")
        message = choice.message
        if not message.tool_calls:
            return message.content
        messages.append(message.model_dump(exclude_none=True))
        for call in message.tool_calls:
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps({"status": get_order(call.function.arguments)}),
                }
            )
    raise SystemExit("No answer after 5 rounds.")


if __name__ == "__main__":
    print(answer(sys.argv[1]))
