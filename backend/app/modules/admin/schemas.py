from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.identity.models import UserRoleType


class AdminPagination(BaseModel):
    page: int
    page_size: int
    total_items: int


class PaginatedAdminList[T](BaseModel):
    items: list[T]
    pagination: AdminPagination


class AdminOverviewResponse(BaseModel):
    pending_businesses: int
    published_businesses: int
    pending_verifications: int
    pending_reviews: int
    open_reports: int
    draft_offers: int
    active_subscriptions: int
    captured_revenue_paise: int
    recent_admin_actions: int


class BulkApproveRequest(BaseModel):
    business_ids: list[UUID] = Field(min_length=1, max_length=25)
    notes: str | None = Field(default=None, max_length=500)


class BulkApproveResponse(BaseModel):
    approved_ids: list[UUID]
    skipped_ids: list[UUID]


class AdminVerificationItem(BaseModel):
    """Redacted verification queue item — never exposes raw private proof_storage_key."""

    id: UUID
    business_id: UUID
    business_name_en: str
    verification_method: str
    status: str
    has_evidence: bool
    notes: str | None = None
    created_at: datetime


class UserStatusChangeRequest(BaseModel):
    is_active: bool
    confirm: bool = False
    reason: str = Field(min_length=3, max_length=500)


class RoleAssignRequest(BaseModel):
    user_id: UUID
    role: UserRoleType
    town_id: UUID | None = None
    confirm: bool = False


class CategoryCreateRequest(BaseModel):
    slug: str = Field(min_length=2, max_length=80)
    name_en: str = Field(min_length=2, max_length=120)
    name_te: str | None = Field(default=None, max_length=120)
    parent_id: UUID | None = None
    icon_name: str | None = None
    sort_order: int = 0


class TownCreateRequest(BaseModel):
    slug: str = Field(min_length=2, max_length=80)
    name_en: str = Field(min_length=2, max_length=120)
    name_te: str | None = Field(default=None, max_length=120)
    state_code: str = Field(min_length=2, max_length=16)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)


class AreaCreateRequest(BaseModel):
    slug: str = Field(min_length=2, max_length=80)
    name_en: str = Field(min_length=2, max_length=120)
    name_te: str | None = Field(default=None, max_length=120)
    pincode: str | None = Field(default=None, max_length=12)


class AdminActivityResponse(BaseModel):
    engagement_totals: dict[str, int]
    admin_actions_by_type: dict[str, int]
    recent_actors: list[dict[str, Any]]
