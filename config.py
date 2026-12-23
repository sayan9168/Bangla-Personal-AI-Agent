from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODELS = {
    "openai": "gpt-6-luna",
    "groq": "openai/gpt-oss-120b",
    "ollama": "llama3.2",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    # Agent
    agent_name: str = "BanglaAgent"
    default_language: Literal["bn", "en"] = "bn"
    timezone: str = "Asia/Kolkata"
    data_dir: str = "data"
    max_memory_messages: int = Field(50, ge=4)
    max_tool_rounds: int = Field(6, ge=1)

    # LLM
    llm_provider: Literal["openai", "groq", "ollama"] = "groq"
    openai_api_key: str = ""
    groq_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    model_name: str = ""
    reasoning_effort: str = ""

    # Used when the main provider fails (outage, rate limit)
    fallback_provider: Literal["", "openai", "groq", "ollama"] = ""
    fallback_model: str = ""

    # Voice messages and photos. auto = a provider that has a key
    stt_provider: Literal["auto", "off", "openai", "groq"] = "auto"
    stt_model: str = ""
    vision_provider: Literal["auto", "off", "openai", "groq", "ollama"] = "auto"
    vision_model: str = ""

    # Long-term memory
    embedding_provider: Literal["auto", "local", "openai", "ollama"] = "auto"
    embedding_model: str = ""

    # Who may talk to the agent (comma separated: tg:123456,wa:919812345678)
    allowed_users: str = ""
    admin_users: str = ""
    rate_limit_per_minute: int = Field(20, ge=1)

    # Telegram
    telegram_bot_token: str = ""

    # WhatsApp
    whatsapp_enabled: bool = False
    whatsapp_bridge_url: str = ""  # empty = start the Node bridge ourselves
    whatsapp_bridge_port: int = 3001
    bridge_secret: str = ""

    # Web
    web_host: str = "127.0.0.1"
    web_port: int = 8000
    dashboard_enabled: bool = True
    dashboard_password: str = ""

    # Tools
    currency: str = "₹"
    tavily_api_key: str = ""
    serper_api_key: str = ""
    shell_enabled: bool = False
    shell_allowed_commands: str = (
        "ls,cat,head,tail,wc,grep,cut,tr,uniq,echo,date,uptime,df,du,free,uname"
    )
    shell_timeout_seconds: int = Field(10, ge=1, le=120)
    imap_host: str = ""
    imap_port: int = 993
    imap_user: str = ""
    imap_password: str = ""
    imap_folder: str = "INBOX"

    @field_validator("timezone")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except Exception as exc:
            raise ValueError(f"unknown timezone {value!r}, use e.g. Asia/Kolkata") from exc
        return value

    @property
    def model(self) -> str:
        return self.model_name or DEFAULT_MODELS[self.llm_provider]

    def api_key(self, provider: str) -> str:
        return {"openai": self.openai_api_key, "groq": self.groq_api_key}.get(provider, "")

    @property
    def email_enabled(self) -> bool:
        return bool(self.imap_host and self.imap_user and self.imap_password)


settings = Settings()
