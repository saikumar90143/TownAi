"""Thin async Redis JSON cache with graceful fallback when Redis is unavailable."""

import hashlib
import json
from typing import Any

from app.core.logging import get_logger
from app.core.redis import redis_manager

logger = get_logger(__name__)


def make_cache_key(namespace: str, payload: dict[str, Any] | str = "") -> str:
    """Build a deterministic short Redis key for public read-only responses."""
    if not payload:
        return f"tp:cache:{namespace}"
    raw = payload if isinstance(payload, str) else json.dumps(payload, sort_keys=True, default=str)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"tp:cache:{namespace}:{digest}"


async def cache_get_json(key: str) -> Any | None:
    """Return cached JSON value or None on miss / Redis unavailable."""
    try:
        client = redis_manager.client
    except RuntimeError:
        return None
    try:
        raw = await client.get(key)
        return json.loads(raw) if raw is not None else None
    except Exception as exc:
        logger.warning("cache_get_failed", key=key, error=exc.__class__.__name__)
        return None


async def cache_set_json(key: str, value: Any, ttl_seconds: int) -> None:
    """Store JSON-serializable value in Redis with TTL; silently skip if unavailable."""
    try:
        client = redis_manager.client
    except RuntimeError:
        return
    try:
        await client.set(key, json.dumps(value, default=str), ex=ttl_seconds)
    except Exception as exc:
        logger.warning("cache_set_failed", key=key, error=exc.__class__.__name__)


async def cache_delete_prefix(prefix: str) -> int:
    """Invalidate keys matching a prefix (best-effort)."""
    try:
        client = redis_manager.client
    except RuntimeError:
        return 0
    deleted = 0
    try:
        async for key in client.scan_iter(match=f"tp:cache:{prefix}*"):
            deleted += int(await client.delete(key))
    except Exception as exc:
        logger.warning("cache_invalidate_failed", prefix=prefix, error=exc.__class__.__name__)
    return deleted
