"""Configuration of the assistant: settings from YAML (behaviour) + secrets from .env (SecretStr).

    from app.assistant.config import get_config, get_secrets
"""
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

CONFIG_DIR = Path(__file__).parent
DEFAULT_YAML = CONFIG_DIR / "assistant.yaml"


class Secrets(BaseSettings):
    """Secrets only from the environment / .env. SecretStr keeps them out of reprs and logs."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gemini_api_key: SecretStr | None = None


class AgentCfg(BaseModel):
    name: str
    domain: str
    languages: list[str]
    max_tool_rounds: int = 6
    memory_messages: int = 20
    suggestions: dict = Field(default_factory=lambda: {"min": 2, "max": 3})


class OnlineEngineCfg(BaseModel):
    provider: str = "gemini"
    model: str
    thinking_level: str = "low"
    timeout_s: float = 60
    base_url: str


class LocalEngineCfg(BaseModel):
    provider: str = "ollama"
    model: str
    base_url: str
    timeout_s: float = 120


class EnginesCfg(BaseModel):
    fallback_chain: list[str]
    online: OnlineEngineCfg
    local: LocalEngineCfg
    fallback_message: str


class ConfidentialityCfg(BaseModel):
    keywords: list[str] = []
    patterns: dict[str, str] = {}


class AuditCfg(BaseModel):
    path: str = "logs/assistant_audit.jsonl"


class HealthCfg(BaseModel):
    timeout_s: float = 5


class AssistantConfig(BaseModel):
    agent: AgentCfg
    engines: EnginesCfg
    confidentiality: ConfidentialityCfg
    audit: AuditCfg = AuditCfg()
    health: HealthCfg = HealthCfg()


def load_config(path: Path = DEFAULT_YAML) -> AssistantConfig:
    with open(path, encoding="utf-8") as f:
        return AssistantConfig.model_validate(yaml.safe_load(f))


@lru_cache(maxsize=1)
def get_config() -> AssistantConfig:
    return load_config()


@lru_cache(maxsize=1)
def get_secrets() -> Secrets:
    return Secrets()
