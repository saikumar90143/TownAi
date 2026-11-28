from redis.asyncio import Redis

from app.core.config import Settings


class RedisManager:
    """Manages async Redis client lifecycle."""

    def __init__(self) -> None:
        self._client: Redis | None = None

    def init(self, settings: Settings) -> None:
        if not settings.redis_url:
            return
        self._client = Redis.from_url(settings.redis_url, decode_responses=True)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @property
    def client(self) -> Redis:
        if self._client is None:
            raise RuntimeError("Redis is not configured. Set REDIS_URL.")
        return self._client

    async def check_health(self) -> dict[str, str]:
        if self._client is None:
            return {"status": "unconfigured"}
        try:
            pong = await self._client.ping()
            return {"status": "ok" if pong else "error"}
        except Exception as exc:
            return {"status": "error", "detail": exc.__class__.__name__}


redis_manager = RedisManager()
