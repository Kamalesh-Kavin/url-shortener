import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import engine
from app.models.url import URL  # noqa: F401 — ensures model is registered
from app.database import Base
from app.redis_client import close_redis, init_redis
from app.routes.url import router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting up...")
    await init_redis()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("DB tables created. Redis connected.")
    yield
    # Shutdown
    logger.info("Shutting down...")
    await close_redis()


app = FastAPI(
    title="URL Shortener",
    description="A production-grade URL shortening service built with FastAPI, PostgreSQL, and Redis.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(router, tags=["urls"])


@app.get("/health")
async def health():
    return {"status": "ok"}
