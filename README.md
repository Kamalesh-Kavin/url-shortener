# URL Shortener

A production-grade URL shortening service built with **FastAPI**, **PostgreSQL**, and **Redis**.

Built as part of a backend system design learning series.

## Features

- Shorten any URL to a 7-character code (Base62 encoded)
- Optional custom aliases
- Optional link expiry (TTL-based)
- 302 redirect with click analytics
- Redis cache-aside for sub-millisecond redirects
- Redis-based rate limiting on the shorten endpoint
- Async click counting (Redis counters, not DB writes on redirect)

## Stack

| Component | Technology |
|---|---|
| API Framework | FastAPI (async) |
| Database | PostgreSQL 16 |
| Cache | Redis 7 |
| ORM | SQLAlchemy 2 (async) |
| Containerization | Docker + Docker Compose |

## Getting Started

### Prerequisites
- Docker and Docker Compose

### Run

```bash
cp .env.example .env
docker compose up --build
```

API available at `http://localhost:8000`
Interactive docs at `http://localhost:8000/docs`

### API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/shorten` | Create a shortened URL |
| `GET` | `/{short_code}` | Redirect to original URL |
| `GET` | `/analytics/{short_code}` | Get click analytics |
| `DELETE` | `/{short_code}` | Delete a shortened URL |
| `GET` | `/health` | Health check |

### Example

```bash
# Shorten a URL
curl -X POST http://localhost:8000/shorten \
  -H "Content-Type: application/json" \
  -d '{"long_url": "https://example.com/very/long/article/url"}'

# Response
{
  "short_code": "FXszp",
  "short_url": "http://localhost:8000/FXszp",
  "long_url": "https://example.com/very/long/article/url",
  "created_at": "2024-01-01T00:00:00Z",
  "expires_at": null
}

# Shorten with custom alias and expiry
curl -X POST http://localhost:8000/shorten \
  -H "Content-Type: application/json" \
  -d '{"long_url": "https://example.com", "custom_alias": "my-link", "expires_in_seconds": 86400}'

# Get analytics
curl http://localhost:8000/analytics/FXszp

# Delete
curl -X DELETE http://localhost:8000/FXszp
```

## Project Structure

```
url-shortener/
├── app/
│   ├── main.py              — FastAPI app, lifespan (startup/shutdown)
│   ├── config.py            — Settings from environment variables
│   ├── database.py          — SQLAlchemy async engine and session
│   ├── redis_client.py      — Redis connection management
│   ├── models/
│   │   └── url.py           — SQLAlchemy URL model
│   ├── schemas/
│   │   └── url.py           — Pydantic request/response schemas
│   ├── routes/
│   │   └── url.py           — FastAPI route handlers
│   ├── services/
│   │   └── url_service.py   — Business logic (shorten, resolve, analytics)
│   └── utils/
│       └── base62.py        — Base62 encode/decode
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
├── DESIGN.md                — System design decisions
└── README.md
```

## Design Decisions

See [DESIGN.md](./DESIGN.md) for a full walkthrough of the design decisions, tradeoffs, and scaling discussion.

## What This Project Teaches

- **Cache-aside pattern** with Redis and TTL management
- **Base62 encoding** for short code generation
- **Async SQLAlchemy** with PostgreSQL
- **Rate limiting** with Redis fixed window counter
- **HTTP redirect semantics** (301 vs 302)
- **Async click counting** — Redis counters instead of DB writes on hot path
- **Docker Compose** for local multi-service development
