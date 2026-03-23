from datetime import datetime
from typing import Optional

from pydantic import BaseModel, HttpUrl, field_validator


class ShortenRequest(BaseModel):
    long_url: str
    custom_alias: Optional[str] = None
    expires_in_seconds: Optional[int] = None

    @field_validator("long_url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("custom_alias")
    @classmethod
    def validate_alias(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if not v.isalnum() and not all(c in "-_" for c in v if not c.isalnum()):
            raise ValueError(
                "Alias must be alphanumeric with optional hyphens/underscores"
            )
        if len(v) < 3 or len(v) > 20:
            raise ValueError("Alias must be between 3 and 20 characters")
        return v


class ShortenResponse(BaseModel):
    short_code: str
    short_url: str
    long_url: str
    created_at: datetime
    expires_at: Optional[datetime]

    model_config = {"from_attributes": True}


class AnalyticsResponse(BaseModel):
    short_code: str
    long_url: str
    click_count: int
    created_at: datetime
    expires_at: Optional[datetime]

    model_config = {"from_attributes": True}
