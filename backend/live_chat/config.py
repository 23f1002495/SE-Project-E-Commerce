"""Configuration helpers for the live chat RAG pipeline."""

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(ENV_PATH, override=False)


class LiveChatSettings(BaseSettings):
    """Runtime configuration for the Gemini-powered live chat."""

    gemini_api_key: str = Field(
        ..., validation_alias=AliasChoices("GEMINI_API_KEY", "GENAI_API_KEY", "GOOGLE_API_KEY")
    )
    model_name: str = Field("models/gemini-2.0-flash", env="GEMINI_MODEL_NAME")
    embedding_model: str = Field("models/text-embedding-004", env="GEMINI_EMBEDDING_MODEL")
    top_k: int = Field(4, env="LIVE_CHAT_TOP_K")
    temperature: float = Field(0.1, env="LIVE_CHAT_TEMPERATURE")  # Low temperature to prevent hallucinations

    model_config = SettingsConfigDict(
        protected_namespaces=("settings_",),
        env_file=".env",
        env_file_encoding="utf-8",
    )


@lru_cache()
def get_settings() -> LiveChatSettings:
    """Return cached settings instance."""

    return LiveChatSettings()

