from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import db_manager
from app.core.exceptions import AppError
from app.core.security import (
    constant_time_equals,
    generate_otp_code,
    generate_token,
    hash_password,
    hash_secret,
    rate_limiter,
    verify_password,
)
from app.modules.identity.models import AuthSession, OtpChallenge, User, UserRole, UserRoleType
from app.modules.identity.repository import (
    AuthSessionRepository,
    OtpChallengeRepository,
    UserRepository,
)
from app.modules.moderation.models import AuditLog

# Precomputed dummy Argon2id hash to keep failed-login timing uniform when user is absent
_DUMMY_PASSWORD_HASH = hash_password("dummy-timing-constant-password")


class AuthService:
    """Authentication, OTP verification, session lifecycle, and security audit logging."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.users = UserRepository(session)
        self.sessions = AuthSessionRepository(session)
        self.otps = OtpChallengeRepository(session)

    async def _audit(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: UUID,
        actor_user_id: UUID | None = None,
        town_id: UUID | None = None,
        after_state: dict[str, Any] | None = None,
        reason: str | None = None,
    ) -> None:
        self.session.add(
            AuditLog(
                town_id=town_id,
                actor_user_id=actor_user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                after_state=after_state,
                reason=reason,
            )
        )
        await self.session.flush()

    async def register(
        self,
        *,
        phone_e164: str,
        email: str | None = None,
        password: str | None = None,
        full_name: str | None = None,
        preferred_locale: str = "en",
        ip_address: str | None = None,
    ) -> tuple[User, str]:
        normalized_email = email.strip().lower() if email else None
        if await self.users.get_by_phone(phone_e164) is not None:
            raise AppError(
                code="CONFLICT",
                message="An account with these details already exists.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if normalized_email and await self.users.get_by_email(normalized_email) is not None:
            raise AppError(
                code="CONFLICT",
                message="An account with these details already exists.",
                status_code=status.HTTP_409_CONFLICT,
            )

        user = await self.users.add(
            User(
                phone_e164=phone_e164,
                email=normalized_email,
                full_name=full_name,
                password_hash=hash_password(password) if password else None,
                preferred_locale=preferred_locale,
            )
        )
        self.session.add(UserRole(user_id=user.id, role=UserRoleType.CUSTOMER, town_id=None))
        await self.session.flush()

        otp_code = await self.request_otp(
            phone_e164=phone_e164, purpose="register", ip_address=ip_address
        )
        await self._audit(
            action="auth.register",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
            after_state={"has_email": normalized_email is not None},
        )
        return user, otp_code

    async def request_otp(
        self,
        *,
        phone_e164: str,
        purpose: str = "login",
        ip_address: str | None = None,
    ) -> str:
        allowed_phone, retry_phone = await rate_limiter.check(
            f"otp:phone:{phone_e164}",
            limit=self.settings.otp_rate_limit_max,
            window_seconds=self.settings.otp_rate_limit_window_seconds,
        )
        if not allowed_phone:
            raise AppError(
                code="RATE_LIMITED",
                message=f"Too many OTP requests. Retry after {retry_phone}s.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if ip_address:
            allowed_ip, retry_ip = await rate_limiter.check(
                f"otp:ip:{ip_address}",
                limit=self.settings.otp_rate_limit_max * 3,
                window_seconds=self.settings.otp_rate_limit_window_seconds,
            )
            if not allowed_ip:
                raise AppError(
                    code="RATE_LIMITED",
                    message=f"Too many OTP requests. Retry after {retry_ip}s.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                )

        now = datetime.now(UTC)
        latest = await self.otps.get_latest_active(phone_e164)
        if latest is not None:
            elapsed = (now - latest.created_at).total_seconds()
            if elapsed < self.settings.otp_resend_cooldown_seconds:
                wait_sec = max(1, int(self.settings.otp_resend_cooldown_seconds - elapsed))
                raise AppError(
                    code="RATE_LIMITED",
                    message=f"Please wait {wait_sec}s before requesting another OTP.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                )
            latest.consumed_at = now

        code = generate_otp_code()
        await self.otps.add(
            OtpChallenge(
                phone_e164=phone_e164,
                purpose=purpose,
                code_hash=hash_secret(code, key=self.settings.auth_secret_key),
                expires_at=now + timedelta(seconds=self.settings.otp_ttl_seconds),
            )
        )
        return code

    async def verify_otp(
        self,
        *,
        phone_e164: str,
        code: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[User, str, str]:
        now = datetime.now(UTC)
        challenge = await self.otps.get_latest_active(phone_e164)
        if challenge is None or challenge.expires_at <= now:
            raise AppError(
                code="INVALID_OTP",
                message="Invalid or expired verification code.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if challenge.attempts >= self.settings.otp_max_attempts:
            challenge.consumed_at = now
            await self.session.flush()
            raise AppError(
                code="INVALID_OTP",
                message="Invalid or expired verification code.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        expected_hash = hash_secret(code, key=self.settings.auth_secret_key)
        if not constant_time_equals(challenge.code_hash, expected_hash):
            challenge.attempts += 1
            if challenge.attempts >= self.settings.otp_max_attempts:
                challenge.consumed_at = now
            await self.session.flush()
            raise AppError(
                code="INVALID_OTP",
                message="Invalid or expired verification code.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        challenge.consumed_at = now
        user = await self.users.get_by_phone(phone_e164)
        if user is None:
            user = await self.users.add(User(phone_e164=phone_e164))
            self.session.add(UserRole(user_id=user.id, role=UserRoleType.CUSTOMER, town_id=None))

        if not user.is_active:
            raise AppError(
                code="UNAUTHORIZED",
                message="Authentication failed.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        user.phone_verified_at = now
        user.last_login_at = now
        raw_token, raw_csrf = await self._create_session(
            user=user, ip_address=ip_address, user_agent=user_agent
        )
        await self._audit(
            action="auth.otp_verified",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
        )
        return user, raw_token, raw_csrf

    async def login_with_password(
        self,
        *,
        identifier: str,
        password: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[User, str, str]:
        norm_id = identifier.strip().lower()
        allowed_id, retry_id = await rate_limiter.check(
            f"login:id:{norm_id}",
            limit=self.settings.login_rate_limit_max,
            window_seconds=self.settings.login_rate_limit_window_seconds,
        )
        if not allowed_id:
            raise AppError(
                code="RATE_LIMITED",
                message=f"Too many login attempts. Retry after {retry_id}s.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if ip_address:
            allowed_ip, retry_ip = await rate_limiter.check(
                f"login:ip:{ip_address}",
                limit=self.settings.login_rate_limit_max * 3,
                window_seconds=self.settings.login_rate_limit_window_seconds,
            )
            if not allowed_ip:
                raise AppError(
                    code="RATE_LIMITED",
                    message=f"Too many login attempts. Retry after {retry_ip}s.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                )

        user = (
            await self.users.get_by_email(norm_id)
            if "@" in norm_id
            else await self.users.get_by_phone(identifier.strip())
        )
        if user is None or not user.password_hash:
            verify_password(_DUMMY_PASSWORD_HASH, password)
            raise AppError(
                code="INVALID_CREDENTIALS",
                message="Invalid credentials.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active or not verify_password(user.password_hash, password):
            async with db_manager.session_scope() as audit_session:
                audit_session.add(
                    AuditLog(
                        actor_user_id=user.id,
                        action="auth.login_failed",
                        entity_type="user",
                        entity_id=user.id,
                    )
                )
            raise AppError(
                code="INVALID_CREDENTIALS",
                message="Invalid credentials.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        user.last_login_at = datetime.now(UTC)
        raw_token, raw_csrf = await self._create_session(
            user=user, ip_address=ip_address, user_agent=user_agent
        )
        await self._audit(
            action="auth.login",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
        )
        return user, raw_token, raw_csrf

    async def _create_session(
        self,
        *,
        user: User,
        ip_address: str | None,
        user_agent: str | None,
    ) -> tuple[str, str]:
        raw_token = generate_token(32)
        raw_csrf = generate_token(24)
        now = datetime.now(UTC)
        await self.sessions.add(
            AuthSession(
                user_id=user.id,
                token_hash=hash_secret(raw_token, key=self.settings.auth_secret_key),
                csrf_token_hash=hash_secret(raw_csrf, key=self.settings.auth_secret_key),
                expires_at=now + timedelta(seconds=self.settings.session_ttl_seconds),
                ip_address=ip_address[:64] if ip_address else None,
                user_agent=user_agent[:255] if user_agent else None,
            )
        )
        return raw_token, raw_csrf

    async def logout(self, auth_session: AuthSession) -> None:
        auth_session.revoked_at = datetime.now(UTC)
        await self.session.flush()
        await self._audit(
            action="auth.logout",
            entity_type="auth_session",
            entity_id=auth_session.id,
            actor_user_id=auth_session.user_id,
        )

    async def logout_all(self, user_id: UUID) -> int:
        count = await self.sessions.revoke_all_for_user(user_id)
        await self._audit(
            action="auth.logout_all",
            entity_type="user",
            entity_id=user_id,
            actor_user_id=user_id,
            after_state={"revoked_sessions": count},
        )
        return count
