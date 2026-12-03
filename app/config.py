"""Application settings, read from environment variables / a local .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _num(name: str, default, cast):
    try:
        return cast(os.getenv(name, default))
    except ValueError:
        return default


class Settings:
    groq_api_key: str = os.getenv("GROQ_API_KEY", "").strip()
    weatherstack_api_key: str = os.getenv("WEATHERSTACK_API_KEY", "").strip()
    tavily_api_key: str = os.getenv("TAVILY_API_KEY", "").strip()  # optional
    chat_model: str = os.getenv("CHAT_MODEL", "openai/gpt-oss-120b")
    temperature: float = _num("TEMPERATURE", 0.2, float)
    max_steps: int = _num("MAX_STEPS", 8, int)  # max tool calls the agent may make per question
    max_history: int = _num("MAX_HISTORY", 20, int)  # past messages sent to the model
    static_dir: Path = BASE_DIR / "static"


settings = Settings()
