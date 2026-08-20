"""Application settings, loaded once from the environment."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


def to_psycopg_dsn(url: str) -> str:
    """Strip the SQLAlchemy dialect suffix so raw psycopg accepts the URL.

    SQLAlchemy wants postgresql+psycopg://..., psycopg wants postgresql://...
    """
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5433

    # Full privilege. Migrations, loading, embedding writes.
    database_url: str

    # Least privilege. The ONLY connection the text-to-SQL path may use.
    readonly_database_url: str

    openai_api_key: str = "sk-replace-me"
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536

    @property
    def database_dsn(self) -> str:
        return to_psycopg_dsn(self.database_url)

    @property
    def readonly_database_dsn(self) -> str:
        return to_psycopg_dsn(self.readonly_database_url)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached accessor. The .env file is read once per process."""
    return Settings()
