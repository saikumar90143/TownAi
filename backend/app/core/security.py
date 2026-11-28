import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.redis import redis_manager

# Argon2id is the default algorithm in argon2-cffi
_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def generate_otp_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_secret(value: str, *, key: str = "") -> str:
    """Deterministic SHA-256 / HMAC-SHA256 digest for session tokens, CSRF tokens, and OTPs."""
    if key:
        return hmac.new(key.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


class RateLimiter:
    """Sliding-window rate limiter using Redis when configured, else in-memory fallback.

    # ponytail: in-memory fallback is single-process only; set REDIS_URL for multi-replica.
    """

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def reset_memory(self) -> None:
        self._buckets.clear()

    async def check(self, key: str, *, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        if redis_manager._client is not None:
            try:
                count = await redis_manager.client.incr(key)
                if count == 1:
                    await redis_manager.client.expire(key, window_seconds)
                if count > limit:
                    ttl = await redis_manager.client.ttl(key)
                    return False, max(1, int(ttl))
                return True, 0
            except Exception:
                pass

        now = time.monotonic()
        bucket = self._buckets[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window_seconds - (now - bucket[0])))
            return False, retry_after
        bucket.append(now)
        return True, 0


rate_limiter = RateLimiter()
