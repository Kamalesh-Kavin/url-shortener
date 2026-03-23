from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    redis_url: str
    base_url: str = "http://localhost:8000"
    rate_limit_max_requests: int = 10
    rate_limit_window_seconds: int = 60
    env: str = "development"

    class Config:
        env_file = ".env"


settings = Settings()
