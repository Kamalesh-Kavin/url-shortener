import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

import redis.asyncio as aioredis

from app.config import settings
from app.database import get_db
from app.redis_client import get_redis
from app.schemas.url import AnalyticsResponse, ShortenRequest, ShortenResponse
from app.services.url_service import URLService

router = APIRouter()
logger = logging.getLogger(__name__)


async def check_rate_limit(request: Request, redis: aioredis.Redis):
    """
    Fixed window rate limiter using Redis.
    Key: ratelimit:{ip}:{window_start}
    """
    client_ip = request.client.host
    window = int(time.time()) // settings.rate_limit_window_seconds
    key = f"ratelimit:{client_ip}:{window}"

    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, settings.rate_limit_window_seconds)

    if count > settings.rate_limit_max_requests:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Max {settings.rate_limit_max_requests} requests per {settings.rate_limit_window_seconds}s.",
        )


@router.post("/shorten", response_model=ShortenResponse, status_code=201)
async def shorten_url(
    request: Request,
    body: ShortenRequest,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Shorten a long URL."""
    await check_rate_limit(request, redis)

    service = URLService(db, redis)
    try:
        return await service.shorten(body)
    except Exception as e:
        if "unique" in str(e).lower() or "duplicate" in str(e).lower():
            raise HTTPException(status_code=409, detail="Custom alias already taken.")
        logger.exception("Failed to shorten URL")
        raise HTTPException(status_code=500, detail="Internal server error.")


@router.get("/analytics/{short_code}", response_model=AnalyticsResponse)
async def get_analytics(
    short_code: str,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Get analytics for a shortened URL."""
    service = URLService(db, redis)
    analytics = await service.get_analytics(short_code)
    if not analytics:
        raise HTTPException(status_code=404, detail="Short URL not found.")
    return analytics


@router.delete("/{short_code}", status_code=204)
async def delete_url(
    short_code: str,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Delete a shortened URL."""
    service = URLService(db, redis)
    deleted = await service.delete(short_code)
    if not deleted:
        raise HTTPException(status_code=404, detail="Short URL not found.")
    return Response(status_code=204)


@router.get("/{short_code}")
async def redirect_url(
    short_code: str,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Redirect to the original URL."""
    service = URLService(db, redis)
    long_url = await service.resolve(short_code)

    if long_url is None:
        # Check if it existed but is expired
        if await service.is_expired(short_code):
            raise HTTPException(status_code=410, detail="This link has expired.")
        raise HTTPException(status_code=404, detail="Short URL not found.")

    return Response(
        status_code=302,
        headers={"Location": long_url},
    )
