import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./.data/shield.db")
    demo_auth_enabled: bool = os.getenv("SHIELD_DEMO_AUTH", "true").lower() == "true"
    environment: str = os.getenv("SHIELD_ENV", "local")


settings = Settings()
