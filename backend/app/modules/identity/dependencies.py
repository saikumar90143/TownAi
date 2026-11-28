from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from fastapi import Depends, Path, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import db_manager, get_db_session
from app.core.exceptions import AppError
from app.core.security import constant_time_equals, hash_secret
from app.modules.identity.models import AuthSession, User, UserRole, UserRoleType
from app.modules.identity.repository import AuthSessionRepository, UserRepository
from app.modules.listings.models import BusinessMembership, MembershipRole
from app.modules.moderation.models import AuditLog


@dataclass
class AuthContext:
    user: User
    auth_session: AuthSession
    roles: list[UserRole]

    def has_any_role(self, allowed: set[UserRoleType], *, town_id: UUID | None = None) -> bool:
        for ur in self.roles:
            if ur.role == UserRoleType.SUPER_ADMIN and UserRoleType.SUPER_ADMIN in allowed:
                return True
            if ur.role in allowed and (
                town_id is None or ur.town_id is None or ur.town_id == town_id
            ):
                return True
        return False


async def get_auth_context(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise AppError(
            code="UNAUTHORIZED",
            message="Authentication required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token_hash = hash_secret(raw_token, key=settings.auth_secret_key)
    auth_session = await AuthSessionRepository(session).get_by_token_hash(token_hash)
    now = datetime.now(UTC)
    if (
        auth_session is None
        or auth_session.revoked_at is not None
        or auth_session.expires_at <= now
    ):
        raise AppError(
            code="UNAUTHORIZED",
            message="Session expired or invalid.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user_repo = UserRepository(session)
    user = await user_repo.get(auth_session.user_id)
    if user is None or not user.is_active:
        raise AppError(
            code="UNAUTHORIZED",
            message="Session expired or invalid.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    roles = await user_repo.list_roles(user.id)
    return AuthContext(user=user, auth_session=auth_session, roles=roles)


async def verify_csrf(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """Enforce CSRF token header validation bound to the active server-side session."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return auth

    header_token = request.headers.get("X-CSRF-Token")
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    if not header_token or not cookie_token or not constant_time_equals(header_token, cookie_token):
        raise AppError(
            code="CSRF_FAILED",
            message="CSRF validation failed.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    header_hash = hash_secret(header_token, key=settings.auth_secret_key)
    if not constant_time_equals(header_hash, auth.auth_session.csrf_token_hash):
        raise AppError(
            code="CSRF_FAILED",
            message="CSRF validation failed.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return auth


def require_roles(
    *allowed_roles: UserRoleType,
    require_csrf: bool = True,
) -> Callable[..., AuthContext]:
    """Dependency factory enforcing server-side RBAC on protected endpoints."""
    allowed_set = set(allowed_roles)
    base_dep = verify_csrf if require_csrf else get_auth_context

    async def _dependency(
        auth: AuthContext = Depends(base_dep),
    ) -> AuthContext:
        if not auth.has_any_role(allowed_set):
            async with db_manager.session_scope() as audit_session:
                audit_session.add(
                    AuditLog(
                        actor_user_id=auth.user.id,
                        action="rbac.denied",
                        entity_type="role_guard",
                        entity_id=auth.user.id,
                        after_state={"required_roles": sorted(r.value for r in allowed_set)},
                    )
                )
            raise AppError(
                code="FORBIDDEN",
                message="Insufficient permissions.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return auth

    return _dependency  # type: ignore[return-value]


@dataclass
class BusinessAccessContext:
    auth: AuthContext
    business_id: UUID
    membership: BusinessMembership | None


def require_business_access(
    *allowed_membership_roles: MembershipRole,
    allow_platform_admins: bool = True,
    require_csrf: bool = True,
) -> Callable[..., BusinessAccessContext]:
    """Server-side business membership guard preventing business ID manipulation / IDOR."""
    allowed_memberships = set(allowed_membership_roles) or {
        MembershipRole.OWNER,
        MembershipRole.MANAGER,
        MembershipRole.STAFF,
    }
    base_dep = verify_csrf if require_csrf else get_auth_context

    async def _dependency(
        business_id: UUID = Path(...),
        auth: AuthContext = Depends(base_dep),
        session: AsyncSession = Depends(get_db_session),
    ) -> BusinessAccessContext:
        user_repo = UserRepository(session)

        if allow_platform_admins and auth.has_any_role(
            {UserRoleType.ADMIN, UserRoleType.SUPER_ADMIN}
        ):
            if not await user_repo.business_exists(business_id):
                raise AppError(
                    code="NOT_FOUND",
                    message="Business not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            return BusinessAccessContext(auth=auth, business_id=business_id, membership=None)

        membership = await user_repo.get_business_membership(auth.user.id, business_id)
        if membership is None or membership.role not in allowed_memberships:
            async with db_manager.session_scope() as audit_session:
                audit_session.add(
                    AuditLog(
                        actor_user_id=auth.user.id,
                        action="rbac.business_access_denied",
                        entity_type="business",
                        entity_id=business_id,
                    )
                )
            raise AppError(
                code="FORBIDDEN",
                message="You do not have access to this business.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        return BusinessAccessContext(auth=auth, business_id=business_id, membership=membership)

    return _dependency  # type: ignore[return-value]
