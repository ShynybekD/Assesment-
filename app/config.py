"""
Конфигурация приложения. Все настройки читаются из переменных окружения
(см. .env.example). Секреты никогда не хранятся в репозитории.
"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "AI Product Moderation Service"
    environment: str = "development"

    # База данных. Для прототипа по умолчанию используется SQLite (упрощение,
    # см. раздел "Допущения" в README). В docker-compose используется PostgreSQL.
    database_url: str = "sqlite:///./moderation.db"

    # Кеш. Если REDIS_URL не задан — используется in-memory TTL-кеш процесса.
    redis_url: str | None = None
    cache_ttl_seconds: int = 3600

    # AI Gateway: "mock" (детерминированная заглушка, работает без ключей)
    # или "anthropic" (реальный вызов Claude API, требует ANTHROPIC_API_KEY).
    ai_provider: str = "mock"
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-4-6"
    ai_prompt_version: str = "v1.0.0"
    ai_timeout_seconds: float = 8.0
    ai_max_retries: int = 2

    # Пороговые значения бизнес-логики (вынесены в конфиг, а не зашиты в код)
    profanity_manual_review_threshold: float = 0.85
    profanity_autofix_threshold: float = 0.6
    duplicate_manual_review_threshold: float = 0.90
    duplicate_fuzzy_threshold: float = 0.82
    duplicate_semantic_threshold: float = 0.80

    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
