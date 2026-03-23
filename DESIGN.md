# Design Document — URL Shortener

## Problem Statement

Build a service that converts long URLs into short, shareable codes, with support for analytics, expiry, and rate limiting.

---

## Key Design Decisions

### 1. Short Code Generation — Base62 over Hashing

**Decision:** Use Base62 encoding of the PostgreSQL auto-increment ID.

**Why not MD5/SHA256 hash?**
- Hash of the long URL always produces the same code for the same URL — two users shortening the same URL would get the same code, sharing analytics and expiry settings. That's wrong.
- Hash collisions (even truncated to 7 chars) require retry logic and a DB check on every creation.
- Hashes are not monotonically increasing — no natural ordering.

**Why Base62?**
- Auto-increment ID is guaranteed unique — zero collision risk.
- 7 Base62 chars = 62^7 ≈ 3.5 trillion codes — more than enough.
- Short codes are URL-safe (no `+`, `/`, `=`).
- Simple, no extra randomness or entropy needed.

**Tradeoff:** Sequential IDs are mildly predictable (someone could enumerate `FXsza`, `FXszb`, ...). For a public service this is acceptable. If enumeration is a concern, use random Base62 tokens instead.

---

### 2. Redirect Type — 302 over 301

**Decision:** Use `302 Found` for all redirects.

**Why not 301?**
- `301 Permanent Redirect` is cached by browsers indefinitely. After the first visit, the browser goes directly to the destination — our server never sees the request. Analytics are broken for every browser that visited once.

**Tradeoff:** Every redirect pays an extra ~10-50ms for the hop through our server. This is acceptable — we mitigate it with Redis caching so the server response is fast anyway.

---

### 3. Caching — Cache-Aside with Redis

**Decision:** Cache-aside pattern. On redirect, check Redis first. On miss, query Postgres and populate cache.

**Cache key:** `url:{short_code}` → `long_url`

**TTL strategy:**
- Default: 24 hours
- If link has an expiry: `min(24h, time_until_expiry)`
- On delete: explicitly `DEL url:{short_code}` from Redis

**Why not write-through?**
- On link creation, the link may never be accessed. Write-through would fill Redis with cold data. Cache-aside only caches what's actually read.

**Cache failure strategy:** If Redis is down, reads fall back to Postgres. The service degrades in performance but stays up. Redis is an optimization, not a hard dependency for correctness.

---

### 4. Analytics — Async Redis Counters

**Decision:** On every redirect, `INCR clicks:{short_code}` in Redis. A background job (to be implemented) flushes these counters to Postgres periodically.

**Why not `UPDATE urls SET click_count = click_count + 1`?**
- At 100K redirects/sec, this creates 100K write transactions/sec on Postgres. That's a hard bottleneck.
- Redis `INCR` is O(1), ~0.1ms, and handles 100K+ ops/sec easily on a single node.

**Tradeoff:** Click counts in Postgres may lag by up to 60 seconds. Acceptable for analytics. The `/analytics` endpoint compensates by adding the Redis pending count to the DB count at read time.

---

### 5. Rate Limiting — Fixed Window Counter in Redis

**Decision:** Fixed window counter per IP. `INCR ratelimit:{ip}:{window}` with TTL = window size.

**Why fixed window over sliding window?**
- Fixed window is simple to implement correctly with Redis INCR + EXPIRE.
- Sliding window log requires storing all request timestamps (memory-heavy at scale).
- The edge case (burst at window boundary) is acceptable for this use case.

**Known weakness:** A user can make `2 * limit` requests in 2 seconds if they straddle the window boundary. For a URL shortener, this is fine. For a payments API, use token bucket instead.

---

### 6. Database Schema

**Decision:** Single `urls` table with a `click_count` denormalized column, no separate `clicks` table in the MVP.

**Why no clicks table initially?**
- Simplicity. A separate clicks table with one row per click grows very fast (at 100K redirects/sec, that's 8.6B rows/day).
- For detailed analytics (timestamps, referrers, IPs), you'd add a clicks table later and stream to ClickHouse or TimescaleDB.

**The `short_code` index:**
```sql
CREATE INDEX idx_urls_short_code ON urls(short_code);
```
This is the most critical index. Every redirect does `WHERE short_code = ?`. Without it, Postgres does a full table scan on every redirect. With it, O(log n) lookup.

---

## Scaling Discussion

### Current design handles:
- ~50K redirects/sec (Redis bottleneck is much higher; Postgres read replicas handle DB fallback)
- ~1K writes/sec (Postgres write capacity on decent hardware)

### To scale to 500K redirects/sec:
1. Redis cluster — distribute hot keys across multiple shards
2. More API server instances behind load balancer (already stateless)
3. Postgres read replicas for cache misses

### To scale to 1B URLs stored:
1. Postgres handles ~500M rows with proper indexing on modern hardware
2. Beyond that: shard by `short_code` hash across multiple Postgres instances
3. Or migrate URL storage to DynamoDB/Cassandra (simple key-value, designed for massive scale)

### Bottlenecks in current design:
1. **Single Postgres write for new URLs** — acceptable until ~5K writes/sec
2. **Redis single instance** — handles ~100K ops/sec, cluster needed beyond that
3. **`click_count` flush job** — not implemented yet; needs to be idempotent

---

## What's Not Implemented (Intentionally)

| Feature | Why Skipped |
|---|---|
| User authentication | Out of scope for system design learning focus |
| Click flush background job | Next iteration — teaches Celery/asyncio background tasks |
| Custom domains | Requires DNS config, out of scope |
| Spam/abuse protection | Google Safe Browsing API integration — future work |
| Alembic migrations | Using `create_all` for simplicity; production should use Alembic |
