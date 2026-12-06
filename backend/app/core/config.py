from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "local"
    database_url: str = "sqlite:///./ofi_aip.db"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    upload_dir: str = "./storage/uploads"
    max_upload_mb: int = 25
    auth_session_hours: int = Field(default=12, ge=1, le=168)
    auth_secure_cookies: bool | None = None
    public_demo_read_only: bool = False

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [value.strip() for value in self.cors_origins.split(",") if value.strip()]

    @property
    def auth_cookie_secure(self) -> bool:
        if self.auth_secure_cookies is not None:
            return self.auth_secure_cookies
        return self.app_env.lower() not in {"local", "development", "test"}


settings = Settings()

