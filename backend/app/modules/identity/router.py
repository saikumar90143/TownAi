from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db_session
from app.modules.identity.dependencies import (
    AuthContext,
    BusinessAccessContext,
    get_auth_context,
    require_business_access,
    require_roles,
    verify_csrf,
)
from app.modules.identity.models import UserRoleType
from app.modules.identity.repository import UserRepository
from app.modules.identity.schemas import (
    BusinessMembershipSummary,
    MessageResponse,
    OtpDispatchResponse,
    OtpRequest,
    OtpVerifyRequest,
    PasswordLoginRequest,
    RegisterRequest,
    RoleSummary,
    UserProfileResponse,
)
from app.modules.identity.service import AuthService
from app.modules.listings.models import MembershipRole
from app.shared.schemas import ApiResponse, ResponseMeta

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])
guard_router = APIRouter(tags=["Authorization Guards"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _set_auth_cookies(
    response: Response, *, raw_token: str, raw_csrf: str, settings: Settings
) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=raw_csrf,
        max_age=settings.session_ttl_seconds,
        httponly=False,
        secure=settings.effective_cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")


def _meta(request: Request) -> ResponseMeta:
    return ResponseMeta(request_id=getattr(request.state, "request_id", None))


@auth_router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[OtpDispatchResponse],
)
async def register(
    body: RegisterRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[OtpDispatchResponse]:
    svc = AuthService(session, settings)
    _user, otp_code = await svc.register(
        phone_e164=body.phone_e164,
        email=body.email,
        password=body.password,
        full_name=body.full_name,
        preferred_locale=body.preferred_locale,
        ip_address=_client_ip(request),
    )
    return ApiResponse(
        data=OtpDispatchResponse(
            message="Registration initiated. Verify your phone with the OTP sent.",
            expires_in_seconds=settings.otp_ttl_seconds,
            dev_otp_code=otp_code if settings.app_env in ("local", "test") else None,
        ),
        meta=_meta(request),
    )


@auth_router.post(
    "/otp/request",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ApiResponse[OtpDispatchResponse],
)
async def request_otp(
    body: OtpRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[OtpDispatchResponse]:
    svc = AuthService(session, settings)
    otp_code = await svc.request_otp(
        phone_e164=body.phone_e164,
        purpose="login",
        ip_address=_client_ip(request),
    )
    return ApiResponse(
        data=OtpDispatchResponse(
            message="If the phone number is valid, a verification code has been sent.",
            expires_in_seconds=settings.otp_ttl_seconds,
            dev_otp_code=otp_code if settings.app_env in ("local", "test") else None,
        ),
        meta=_meta(request),
    )


@auth_router.post("/otp/verify", response_model=ApiResponse[UserProfileResponse])
async def verify_otp(
    body: OtpVerifyRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[UserProfileResponse]:
    svc = AuthService(session, settings)
    user, raw_token, raw_csrf = await svc.verify_otp(
        phone_e164=body.phone_e164,
        code=body.code,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    _set_auth_cookies(response, raw_token=raw_token, raw_csrf=raw_csrf, settings=settings)

    user_repo = UserRepository(session)
    roles = await user_repo.list_roles(user.id)
    memberships = await user_repo.list_business_memberships(user.id)
    return ApiResponse(
        data=UserProfileResponse(
            id=user.id,
            phone_e164=user.phone_e164,
            email=user.email,
            full_name=user.full_name,
            preferred_locale=user.preferred_locale,
            phone_verified_at=user.phone_verified_at,
            roles=[RoleSummary(role=r.role.value, town_id=r.town_id) for r in roles],
            business_memberships=[
                BusinessMembershipSummary(business_id=m.business_id, role=m.role.value)
                for m in memberships
            ],
        ),
        meta=_meta(request),
    )


@auth_router.post("/login", response_model=ApiResponse[UserProfileResponse])
async def login(
    body: PasswordLoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[UserProfileResponse]:
    svc = AuthService(session, settings)
    user, raw_token, raw_csrf = await svc.login_with_password(
        identifier=body.identifier,
        password=body.password,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    _set_auth_cookies(response, raw_token=raw_token, raw_csrf=raw_csrf, settings=settings)

    user_repo = UserRepository(session)
    roles = await user_repo.list_roles(user.id)
    memberships = await user_repo.list_business_memberships(user.id)
    return ApiResponse(
        data=UserProfileResponse(
            id=user.id,
            phone_e164=user.phone_e164,
            email=user.email,
            full_name=user.full_name,
            preferred_locale=user.preferred_locale,
            phone_verified_at=user.phone_verified_at,
            roles=[RoleSummary(role=r.role.value, town_id=r.town_id) for r in roles],
            business_memberships=[
                BusinessMembershipSummary(business_id=m.business_id, role=m.role.value)
                for m in memberships
            ],
        ),
        meta=_meta(request),
    )


@auth_router.post("/logout", response_model=ApiResponse[MessageResponse])
async def logout(
    request: Request,
    response: Response,
    auth: AuthContext = Depends(verify_csrf),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[MessageResponse]:
    await AuthService(session, settings).logout(auth.auth_session)
    _clear_auth_cookies(response, settings)
    return ApiResponse(data=MessageResponse(message="Logged out."), meta=_meta(request))


@auth_router.post("/logout-all", response_model=ApiResponse[MessageResponse])
async def logout_all(
    request: Request,
    response: Response,
    auth: AuthContext = Depends(verify_csrf),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[MessageResponse]:
    count = await AuthService(session, settings).logout_all(auth.user.id)
    _clear_auth_cookies(response, settings)
    return ApiResponse(
        data=MessageResponse(message=f"Revoked {count} active session(s)."),
        meta=_meta(request),
    )


@auth_router.get("/me", response_model=ApiResponse[UserProfileResponse])
async def me(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserProfileResponse]:
    memberships = await UserRepository(session).list_business_memberships(auth.user.id)
    return ApiResponse(
        data=UserProfileResponse(
            id=auth.user.id,
            phone_e164=auth.user.phone_e164,
            email=auth.user.email,
            full_name=auth.user.full_name,
            preferred_locale=auth.user.preferred_locale,
            phone_verified_at=auth.user.phone_verified_at,
            roles=[RoleSummary(role=r.role.value, town_id=r.town_id) for r in auth.roles],
            business_memberships=[
                BusinessMembershipSummary(business_id=m.business_id, role=m.role.value)
                for m in memberships
            ],
        ),
        meta=_meta(request),
    )


# --- Protected Authorization Guard Endpoints (Phase 3 verification, no business CRUD yet) ---


@guard_router.get(
    "/businesses/{business_id}/dashboard",
    response_model=ApiResponse[MessageResponse],
)
async def business_dashboard_guard(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(
            MembershipRole.OWNER,
            MembershipRole.MANAGER,
            MembershipRole.STAFF,
            require_csrf=False,
        )
    ),
) -> ApiResponse[MessageResponse]:
    return ApiResponse(
        data=MessageResponse(
            message=f"Dashboard access granted for business {access.business_id}."
        ),
        meta=_meta(request),
    )


@guard_router.patch(
    "/businesses/{business_id}/settings",
    response_model=ApiResponse[MessageResponse],
)
async def business_settings_guard(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(
            MembershipRole.OWNER,
            MembershipRole.MANAGER,
            require_csrf=True,
        )
    ),
) -> ApiResponse[MessageResponse]:
    return ApiResponse(
        data=MessageResponse(message=f"Settings mutation permitted for {access.business_id}."),
        meta=_meta(request),
    )


@guard_router.post(
    "/admin/moderation/ping",
    response_model=ApiResponse[MessageResponse],
)
async def moderation_guard(
    request: Request,
    _auth: AuthContext = Depends(
        require_roles(
            UserRoleType.MODERATOR,
            UserRoleType.ADMIN,
            UserRoleType.SUPER_ADMIN,
        )
    ),
) -> ApiResponse[MessageResponse]:
    return ApiResponse(
        data=MessageResponse(message="Moderation access granted."), meta=_meta(request)
    )


@guard_router.post(
    "/admin/system/ping",
    response_model=ApiResponse[MessageResponse],
)
async def super_admin_guard(
    request: Request,
    _auth: AuthContext = Depends(require_roles(UserRoleType.SUPER_ADMIN)),
) -> ApiResponse[MessageResponse]:
    return ApiResponse(
        data=MessageResponse(message="Super-admin access granted."), meta=_meta(request)
    )
