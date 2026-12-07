import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")


class Settings(BaseSettings):
    core_api_url: str = os.getenv("CORE_API_URL", "http://127.0.0.1:8000")
    jwt_signing_key: str = os.getenv("JWT_SIGNING_KEY", "")
    jwt_algorithm: str = os.getenv("JWT_ALGORITHM", "HS256")
    edge_db_name: str = os.getenv("EDGE_DB_NAME", "talenthub_edge")
    db_user: str = os.getenv("DB_USER", "dev")
    db_password: str = os.getenv("DB_PASSWORD", "dev")
    db_host: str = os.getenv("DB_HOST", "127.0.0.1")
    db_port: str = os.getenv("DB_PORT", "5433")
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    @property
    def edge_db_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.edge_db_name}"
        )


settings = Settings()