from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    secret_key: str = "dev-secret-change-me"
    database_url: str = "sqlite:///./raskl.db"
    demo_mode: bool = True
    sms_mode: str = "demo"  # demo | phonelink

    pin_max_failures: int = 5
    pin_lock_minutes: int = 15


settings = Settings()
