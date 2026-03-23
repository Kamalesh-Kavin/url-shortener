import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

import redis.asyncio as aioredis

from app.config import settings
from app.models.url import URL
from app.schemas.url import ShortenRequest, ShortenResponse, AnalyticsResponse
from app.utils.base62 import encode_base62

logger = logging.getLogger(__name__)

CACHE_PREFIX = "url:"
CACHE_DEFAULT_TTL = 86400  # 24 hours


class URLService:
    def __init__(self, db: AsyncSession, redis: aioredis.Redis):
        self.db = db
        self.redis = redis

    async def shorten(self, request: ShortenRequest) -> ShortenResponse:
        """Create a new shortened URL."""
        expires_at = None
        if request.expires_in_seconds:
            expires_at = datetime.now(timezone.utc) + timedelta(
                seconds=request.expires_in_seconds
            )

        # Insert with a placeholder short_code first to get the auto-increment ID
        url = URL(
            short_code="__pending__",
            long_url=request.long_url,
            expires_at=expires_at,
        )
        self.db.add(url)
        await self.db.flush()  # Get the ID without committing

        # Use custom alias or encode the DB ID to Base62
        short_code = request.custom_alias or encode_base62(url.id)
        url.short_code = short_code

        await self.db.commit()
        await self.db.refresh(url)

        return ShortenResponse(
            short_code=url.short_code,
            short_url=f"{settings.base_url}/{url.short_code}",
            long_url=url.long_url,
            created_at=url.created_at,
            expires_at=url.expires_at,
        )

    async def resolve(self, short_code: str) -> Optional[str]:
        """
        Resolve a short code to its long URL.
        Cache-aside: check Redis first, fall back to DB.
        Returns None if not found or expired.
        """
        cache_key = f"{CACHE_PREFIX}{short_code}"

        # 1. Check Redis cache
        cached = await self.redis.get(cache_key)
        if cached:
            logger.debug("Cache HIT for %s", short_code)
            # Async: increment click counter in Redis (flushed to DB by background job)
            await self.redis.incr(f"clicks:{short_code}")
            return cached

        logger.debug("Cache MISS for %s", short_code)

        # 2. Fall back to DB
        result = await self.db.execute(select(URL).where(URL.short_code == short_code))
        url = result.scalar_one_or_none()

        if not url:
            return None

        # 3. Check expiry
        if url.expires_at and url.expires_at < datetime.now(timezone.utc):
            return None  # Caller should return 410

        # 4. Populate cache
        ttl = CACHE_DEFAULT_TTL
        if url.expires_at:
            remaining = int(
                (url.expires_at - datetime.now(timezone.utc)).total_seconds()
            )
            ttl = min(ttl, remaining)

        await self.redis.set(cache_key, url.long_url, ex=ttl)
        await self.redis.incr(f"clicks:{short_code}")

        return url.long_url

    async def is_expired(self, short_code: str) -> bool:
        """Check if a short code exists but is expired."""
        result = await self.db.execute(
            select(URL.expires_at).where(URL.short_code == short_code)
        )
        row = result.first()
        if not row:
            return False
        expires_at = row[0]
        return expires_at is not None and expires_at < datetime.now(timezone.utc)

    async def get_analytics(self, short_code: str) -> Optional[AnalyticsResponse]:
        """Get analytics for a short code."""
        result = await self.db.execute(select(URL).where(URL.short_code == short_code))
        url = result.scalar_one_or_none()
        if not url:
            return None

        # Check if there's a pending Redis click count to add
        redis_clicks = await self.redis.get(f"clicks:{short_code}")
        total_clicks = url.click_count + (int(redis_clicks) if redis_clicks else 0)

        return AnalyticsResponse(
            short_code=url.short_code,
            long_url=url.long_url,
            click_count=total_clicks,
            created_at=url.created_at,
            expires_at=url.expires_at,
        )

    async def delete(self, short_code: str) -> bool:
        """Delete a short URL and invalidate cache."""
        result = await self.db.execute(select(URL).where(URL.short_code == short_code))
        url = result.scalar_one_or_none()
        if not url:
            return False

        await self.db.delete(url)
        await self.db.commit()

        # Invalidate cache
        await self.redis.delete(f"{CACHE_PREFIX}{short_code}")
        await self.redis.delete(f"clicks:{short_code}")

        return True
