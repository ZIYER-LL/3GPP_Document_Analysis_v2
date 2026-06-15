from __future__ import annotations

from functools import lru_cache

import redis

from app.core.config import settings


@lru_cache(maxsize=1)
def get_redis_client() -> redis.Redis:
    return redis.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        protocol=2,
    )


def ping_redis() -> bool:
    try:
        return bool(get_redis_client().ping())
    except Exception:
        return False