from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import AuthSession, OtpChallenge, User, UserRole
from app.modules.listings.models import Business, BusinessMembership
from app.shared.repository import BaseRepository


class UserRepository(BaseRepository[User]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, User)

    async def get_by_phone(self, phone_e164: str) -> User | None:
        result = await self.session.execute(select(User).where(User.phone_e164 == phone_e164))
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(User.email == email.lower()))
        return result.scalar_one_or_none()

    async def list_roles(self, user_id: UUID) -> list[UserRole]:
        result = await self.session.execute(select(UserRole).where(UserRole.user_id == user_id))
        return list(result.scalars().all())

    async def list_business_memberships(self, user_id: UUID) -> list[BusinessMembership]:
        result = await self.session.execute(
            select(BusinessMembership).where(
                BusinessMembership.user_id == user_id,
                BusinessMembership.is_active.is_(True),
            )
        )
        return list(result.scalars().all())

    async def get_business_membership(
        self, user_id: UUID, business_id: UUID
    ) -> BusinessMembership | None:
        result = await self.session.execute(
            select(BusinessMembership).where(
                BusinessMembership.user_id == user_id,
                BusinessMembership.business_id == business_id,
                BusinessMembership.is_active.is_(True),
            )
        )
        return result.scalar_one_or_none()

    async def business_exists(self, business_id: UUID) -> bool:
        result = await self.session.execute(
            select(Business.id).where(Business.id == business_id, Business.deleted_at.is_(None))
        )
        return result.scalar_one_or_none() is not None


class AuthSessionRepository(BaseRepository[AuthSession]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, AuthSession)

    async def get_by_token_hash(self, token_hash: str) -> AuthSession | None:
        result = await self.session.execute(
            select(AuthSession).where(AuthSession.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def revoke_all_for_user(self, user_id: UUID) -> int:
        now = datetime.now(UTC)
        result = await self.session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
            .returning(AuthSession.id)
        )
        return len(result.scalars().all())


class OtpChallengeRepository(BaseRepository[OtpChallenge]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, OtpChallenge)

    async def get_latest_active(self, phone_e164: str) -> OtpChallenge | None:
        result = await self.session.execute(
            select(OtpChallenge)
            .where(
                OtpChallenge.phone_e164 == phone_e164,
                OtpChallenge.consumed_at.is_(None),
            )
            .order_by(OtpChallenge.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()
