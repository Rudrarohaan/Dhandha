from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Business Saathi"
    database_url: str = "sqlite:///./business_saathi.db"
    secret_key: str = "dev-secret-key-change-me-before-production-32bytes"
    access_token_expire_minutes: int = 60 * 24 * 7

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    telegram_bot_token: str = ""
    telegram_mode: str = "polling"  # "polling" | "webhook" | "disabled"
    telegram_webhook_url: str = ""

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True
    allow_dev_reset_code: bool = True

    default_anomaly_threshold_pct: int = 40


settings = Settings()
