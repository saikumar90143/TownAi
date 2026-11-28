from app.core.security import (
    constant_time_equals,
    generate_otp_code,
    hash_password,
    hash_secret,
    rate_limiter,
    verify_password,
)


def test_argon2id_password_hashing() -> None:
    hashed = hash_password("S3cure!Passw0rd")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "S3cure!Passw0rd") is True
    assert verify_password(hashed, "wrong-password") is False


def test_otp_and_hmac_helpers() -> None:
    otp = generate_otp_code()
    assert len(otp) == 6
    assert otp.isdigit()
    digest_a = hash_secret(otp, key="test-key")
    digest_b = hash_secret(otp, key="test-key")
    assert constant_time_equals(digest_a, digest_b)
    assert not constant_time_equals(digest_a, hash_secret("000000", key="other-key"))


async def test_rate_limiter_enforces_window_limit() -> None:
    rate_limiter.reset_memory()
    key = "unit:rate-limit"
    assert (await rate_limiter.check(key, limit=2, window_seconds=60))[0] is True
    assert (await rate_limiter.check(key, limit=2, window_seconds=60))[0] is True
    allowed, retry_after = await rate_limiter.check(key, limit=2, window_seconds=60)
    assert allowed is False
    assert retry_after >= 1
