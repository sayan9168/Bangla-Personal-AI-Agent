from pydantic_settings import BaseSettings
from typing import Literal


class Settings(BaseSettings):
    telegram_bot_token: str = ""
    llm_provider: Literal["openai", "groq", "ollama"] = "groq"
    openai_api_key: str = ""
    groq_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    model_name: str = "llama3.2"
    default_language: Literal["bn", "en"] = "bn"
    whatsapp_enabled: bool = False
    agent_name: str = "BanglaAgent"
    max_memory_messages: int = 50

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
