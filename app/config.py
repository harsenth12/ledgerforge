
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./ledgerforge.db"
    data_dir: str = "03_Data/csv"
    secret_key: str = "dev-only-change-me"
    redis_url: str = "redis://localhost:6379/0"
    app_env: str = "development"

    @model_validator(mode="after")
    def require_production_secret(self):
        if (
            self.app_env.casefold() == "production"
            and self.secret_key == "dev-only-change-me"
        ):
            raise ValueError(
                "SECRET_KEY must be configured when APP_ENV=production"
            )
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


settings = Settings()
