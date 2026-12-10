from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    secret_key: str = "dev-secret-change-me"
    database_url: str = "sqlite:///./raskl.db"
    demo_mode: bool = True
    sms_mode: str = "demo"  # demo | phonelink

    # Assistant. Provider "auto": Gemini if GEMINI_API_KEY (free tier), else Claude if ANTHROPIC_API_KEY,
    # else the local intent classifier.
    assistant_provider: str = "auto"  # auto | gemini | claude | rules
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-flash-lite-latest"  # fast on the free tier (~1-3 s); flash is ~40 s there
    gemini_thinking: str = "low"  # low | medium | high
    anthropic_api_key: str | None = None
    assistant_llm: bool = True
    assistant_model: str = "claude-opus-5-5"
    assistant_effort: str = "medium"  # low | medium | high
    assistant_history_turns: int = 8  # user+assistant exchanges kept as memory

    pin_max_failures: int = 5
    pin_lock_minutes: int = 15


settings = Settings()
