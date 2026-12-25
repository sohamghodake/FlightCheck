import os
from os import environ, getenv

KEY = os.environ["GROQ_API_KEY"]
URL = os.environ.get("GROQ_BASE_URL", "https://api.groq.com")
MODEL = os.getenv("LLM_MODEL")
REGION = environ.get("REGION")
DEBUG = getenv("DEBUG", "0")
