import re
from datetime import datetime, time
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.catalog.models import AttributeValueType, TagStatus
from app.modules.listings.models import (
    BusinessStatus,
    BusinessTagStatus,
    CatalogItemType,
    InvitationStatus,
    MediaStatus,
    MediaType,
    MembershipRole,
    OfferStatus,
    PriceRange,
)

E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")
HTTP_URL_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _opt_email(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    cleaned = v.strip().lower()
    if len(cleaned) > 255 or not EMAIL_RE.match(cleaned):
        raise ValueError("Must be a valid email address.")
    return cleaned


def _opt_phone(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    cleaned = re.sub(r"[\s\-()]+", "", v.strip())
    if re.fullmatch(r"[6-9]\d{9}", cleaned):
        cleaned = f"+91{cleaned}"
    elif re.fullmatch(r"0[6-9]\d{9}", cleaned):
        cleaned = f"+91{cleaned[1:]}"
    elif re.fullmatch(r"91[6-9]\d{9}", cleaned):
        cleaned = f"+{cleaned}"
    if not E164_RE.match(cleaned):
        raise ValueError(
            "Enter a valid 10-digit mobile number or E.164 format (e.g., +919876543210)."
        )
    return cleaned


def _opt_url(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    cleaned = v.strip()
    if not HTTP_URL_RE.match(cleaned):
        raise ValueError("URL must start with http:// or https://.")
    return cleaned


class LocationPoint(BaseModel):
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)


class BusinessCreateRequest(BaseModel):
    town_id: UUID
    area_id: UUID | None = None
    name_en: str = Field(min_length=2, max_length=160)
    name_te: str | None = Field(default=None, max_length=160)
    short_description_en: str | None = Field(default=None, max_length=2000)
    short_description_te: str | None = Field(default=None, max_length=2000)
    address_line_en: str | None = Field(default=None, max_length=500)
    address_line_te: str | None = Field(default=None, max_length=500)
    landmark_en: str | None = Field(default=None, max_length=160)
    landmark_te: str | None = Field(default=None, max_length=160)
    primary_phone: str | None = None
    secondary_phone: str | None = None
    whatsapp_phone: str | None = None
    website_url: str | None = None
    social_links: dict[str, str] = Field(default_factory=dict)
    location: LocationPoint
    category_ids: list[UUID] = Field(min_length=1, max_length=5)

    @field_validator("primary_phone", "secondary_phone", "whatsapp_phone")
    @classmethod
    def check_phones(cls, v: str | None) -> str | None:
        return _opt_phone(v)

    @field_validator("website_url")
    @classmethod
    def check_website(cls, v: str | None) -> str | None:
        return _opt_url(v)

    @field_validator("social_links")
    @classmethod
    def check_socials(cls, v: dict[str, str]) -> dict[str, str]:
        cleaned: dict[str, str] = {}
        for k, url in v.items():
            if url.strip():
                validated = _opt_url(url)
                if validated:
                    cleaned[k.strip().lower()[:32]] = validated
        return cleaned


class BusinessUpdateRequest(BaseModel):
    area_id: UUID | None = None
    name_en: str | None = Field(default=None, min_length=2, max_length=160)
    name_te: str | None = Field(default=None, max_length=160)
    short_description_en: str | None = Field(default=None, max_length=2000)
    short_description_te: str | None = Field(default=None, max_length=2000)
    address_line_en: str | None = Field(default=None, max_length=500)
    address_line_te: str | None = Field(default=None, max_length=500)
    landmark_en: str | None = Field(default=None, max_length=160)
    landmark_te: str | None = Field(default=None, max_length=160)
    primary_phone: str | None = None
    secondary_phone: str | None = None
    whatsapp_phone: str | None = None
    email: str | None = None
    website_url: str | None = None
    social_links: dict[str, str] | None = None
    onboarding_step: int | None = Field(default=None, ge=1, le=4)
    has_physical_premises: bool | None = None
    price_range: PriceRange | None = None
    payment_methods: list[str] | None = None
    attributes: dict[str, Any] | None = None
    location: LocationPoint | None = None
    category_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=5)
    primary_category_id: UUID | None = None
    secondary_category_ids: list[UUID] | None = Field(default=None, max_length=4)

    @field_validator("primary_phone", "secondary_phone", "whatsapp_phone")
    @classmethod
    def check_phones(cls, v: str | None) -> str | None:
        return _opt_phone(v)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str | None) -> str | None:
        return _opt_email(v)

    @field_validator("website_url")
    @classmethod
    def check_website(cls, v: str | None) -> str | None:
        return _opt_url(v)

    @field_validator("social_links")
    @classmethod
    def check_socials(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        if v is None:
            return None
        cleaned: dict[str, str] = {}
        for k, url in v.items():
            if url.strip():
                validated = _opt_url(url)
                if validated:
                    cleaned[k.strip().lower()[:32]] = validated
        return cleaned


class CompletenessItem(BaseModel):
    key: str
    label: str
    completed: bool


class CompletenessReport(BaseModel):
    score: int
    items: list[CompletenessItem]


class BusinessResponse(BaseModel):
    id: UUID
    town_id: UUID
    area_id: UUID | None = None
    slug: str
    name_en: str
    name_te: str | None = None
    short_description_en: str | None = None
    short_description_te: str | None = None
    address_line_en: str | None = None
    address_line_te: str | None = None
    landmark_en: str | None = None
    landmark_te: str | None = None
    status: BusinessStatus
    primary_phone: str | None = None
    secondary_phone: str | None = None
    whatsapp_phone: str | None = None
    email: str | None = None
    website_url: str | None = None
    social_links: dict[str, str] = Field(default_factory=dict)
    onboarding_step: int = 1
    has_physical_premises: bool = True
    price_range: str | None = None
    payment_methods: list[str] = Field(default_factory=list)
    attributes: dict[str, Any] = Field(default_factory=dict)
    location: LocationPoint | None = None
    category_ids: list[UUID] = Field(default_factory=list)
    primary_category_id: UUID | None = None
    secondary_category_ids: list[UUID] = Field(default_factory=list)
    is_verified: bool
    verified_at: datetime | None = None
    completeness: CompletenessReport
    created_at: datetime
    updated_at: datetime


class BusinessHourInput(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    open_time: time | None = None
    close_time: time | None = None
    is_closed: bool = False
    is_24_hours: bool = False

    @model_validator(mode="after")
    def validate_times(self) -> "BusinessHourInput":
        if (
            not self.is_closed
            and not self.is_24_hours
            and (self.open_time is None or self.close_time is None)
        ):
            raise ValueError("open_time and close_time are required unless closed or 24 hours.")
        return self


class BusinessHoursReplaceRequest(BaseModel):
    hours: list[BusinessHourInput] = Field(max_length=21)


class BusinessHourResponse(BaseModel):
    id: UUID
    day_of_week: int
    open_time: time | None = None
    close_time: time | None = None
    is_closed: bool
    is_24_hours: bool


class CatalogItemCreateRequest(BaseModel):
    item_type: CatalogItemType
    name_en: str = Field(min_length=2, max_length=160)
    name_te: str | None = Field(default=None, max_length=160)
    description_en: str | None = Field(default=None, max_length=1000)
    description_te: str | None = Field(default=None, max_length=1000)
    price_paise: int | None = Field(default=None, ge=0)
    is_available: bool = True
    sort_order: int = 0


class CatalogItemResponse(BaseModel):
    id: UUID
    item_type: CatalogItemType
    name_en: str
    name_te: str | None = None
    description_en: str | None = None
    description_te: str | None = None
    price_paise: int | None = None
    currency_code: str
    is_available: bool
    sort_order: int


class MediaResponse(BaseModel):
    id: UUID
    media_type: MediaType
    storage_key: str
    storage_provider: str = "local"
    mime_type: str
    size_bytes: int
    width_px: int | None = None
    height_px: int | None = None
    is_private: bool = False
    status: MediaStatus
    is_cover: bool
    sort_order: int


class MediaPresignRequest(BaseModel):
    media_type: MediaType = MediaType.PHOTO
    mime_type: str = Field(pattern="^image/(jpeg|png|webp)$")
    size_bytes: int = Field(gt=0, le=5 * 1024 * 1024)


class MediaPresignResponse(BaseModel):
    provider: str
    storage_key: str
    upload_url: str
    method: str
    headers: dict[str, str] = Field(default_factory=dict)
    expires_in_seconds: int


class MediaUpdateRequest(BaseModel):
    media_type: MediaType | None = None
    is_cover: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=1000)


class OfferCreateRequest(BaseModel):
    title_en: str = Field(min_length=3, max_length=160)
    title_te: str | None = Field(default=None, max_length=160)
    description_en: str | None = Field(default=None, max_length=1000)
    description_te: str | None = Field(default=None, max_length=1000)
    starts_at: datetime
    ends_at: datetime

    @model_validator(mode="after")
    def validate_dates(self) -> "OfferCreateRequest":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at.")
        return self


class OfferResponse(BaseModel):
    id: UUID
    title_en: str
    title_te: str | None = None
    description_en: str | None = None
    description_te: str | None = None
    status: OfferStatus
    starts_at: datetime
    ends_at: datetime


class StaffInviteRequest(BaseModel):
    invited_phone_e164: str | None = None
    invited_email: str | None = None
    role: MembershipRole = MembershipRole.STAFF

    @field_validator("invited_phone_e164")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        return _opt_phone(v)

    @model_validator(mode="after")
    def check_contact(self) -> "StaffInviteRequest":
        if not self.invited_phone_e164 and not (self.invited_email and self.invited_email.strip()):
            raise ValueError("Either invited_phone_e164 or invited_email is required.")
        if self.role == MembershipRole.OWNER:
            raise ValueError("Cannot invite directly as owner; choose manager or staff.")
        return self


class TeamMemberResponse(BaseModel):
    membership_id: UUID
    user_id: UUID
    full_name: str | None = None
    phone_e164: str | None = None
    email: str | None = None
    role: MembershipRole
    is_active: bool


class StaffInvitationResponse(BaseModel):
    id: UUID
    invited_phone_e164: str | None = None
    invited_email: str | None = None
    role: MembershipRole
    status: InvitationStatus
    expires_at: datetime


class TeamOverviewResponse(BaseModel):
    members: list[TeamMemberResponse]
    invitations: list[StaffInvitationResponse]


class EngagementSummaryResponse(BaseModel):
    profile_views: int
    call_clicks: int
    whatsapp_clicks: int
    directions_clicks: int
    share_clicks: int
    offer_views: int


class SubscriptionSummaryResponse(BaseModel):
    current_tier: str
    status: str
    payment_integration_enabled: bool = False
    ends_at: datetime | None = None
    available_plans: list[dict[str, object]] = Field(default_factory=list)


class ModerationDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    notes: str | None = Field(default=None, max_length=1000)


# --- 4-Step Onboarding, Discoverability, Tags & Dynamic Attributes ---


class BusinessDraftCreateRequest(BaseModel):
    town_id: UUID
    name_en: str = Field(min_length=2, max_length=160)
    name_te: str | None = Field(default=None, max_length=160)
    short_description_en: str = Field(min_length=10, max_length=2000)
    short_description_te: str | None = Field(default=None, max_length=2000)
    primary_category_id: UUID
    secondary_category_ids: list[UUID] = Field(default_factory=list, max_length=4)
    primary_phone: str | None = None
    email: str | None = None

    @field_validator("primary_phone")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        return _opt_phone(v)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str | None) -> str | None:
        return _opt_email(v)


class BusinessIdentityUpdateRequest(BaseModel):
    name_en: str = Field(min_length=2, max_length=160)
    name_te: str | None = Field(default=None, max_length=160)
    short_description_en: str = Field(min_length=10, max_length=2000)
    short_description_te: str | None = Field(default=None, max_length=2000)
    primary_category_id: UUID
    secondary_category_ids: list[UUID] = Field(default_factory=list, max_length=4)
    primary_phone: str | None = None
    email: str | None = None

    @field_validator("primary_phone")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        return _opt_phone(v)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str | None) -> str | None:
        return _opt_email(v)


class ServiceAreaInput(BaseModel):
    area_id: UUID | None = None
    radius_km: float | None = Field(default=None, gt=0, le=100)
    notes: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_target(self) -> "ServiceAreaInput":
        if self.area_id is None and self.radius_km is None:
            raise ValueError("Provide either area_id or radius_km for a service coverage entry.")
        return self


class ServiceAreaResponse(BaseModel):
    id: UUID
    town_id: UUID
    area_id: UUID | None = None
    radius_km: float | None = None
    notes: str | None = None


class BusinessLocationUpdateRequest(BaseModel):
    town_id: UUID | None = None
    area_id: UUID | None = None
    address_line_en: str | None = Field(default=None, max_length=500)
    address_line_te: str | None = Field(default=None, max_length=500)
    landmark_en: str | None = Field(default=None, max_length=160)
    landmark_te: str | None = Field(default=None, max_length=160)
    has_physical_premises: bool = True
    location: LocationPoint | None = None
    service_areas: list[ServiceAreaInput] = Field(default_factory=list, max_length=25)

    @model_validator(mode="after")
    def validate_premises(self) -> "BusinessLocationUpdateRequest":
        if self.has_physical_premises and self.location is None:
            raise ValueError("Map location is required for businesses with physical premises.")
        return self


class TagResponse(BaseModel):
    id: UUID
    slug: str
    name_en: str
    name_te: str | None = None
    transliterations: list[str] = Field(default_factory=list)
    category_id: UUID | None = None
    status: TagStatus
    is_active: bool


class TagSuggestionInput(BaseModel):
    name_en: str = Field(min_length=2, max_length=60)
    name_te: str | None = Field(default=None, max_length=120)
    transliterations: list[str] = Field(default_factory=list, max_length=5)


class BusinessTagResponse(BaseModel):
    tag_id: UUID
    slug: str
    name_en: str
    name_te: str | None = None
    transliterations: list[str] = Field(default_factory=list)
    status: BusinessTagStatus


class DiscoverabilityItemInput(BaseModel):
    name_en: str = Field(min_length=2, max_length=160)
    name_te: str | None = Field(default=None, max_length=160)
    description_en: str | None = Field(default=None, max_length=500)
    price_paise: int | None = Field(default=None, ge=0)


class BusinessDiscoverabilityUpdateRequest(BaseModel):
    tag_ids: list[UUID] = Field(default_factory=list, max_length=10)
    suggested_tags: list[TagSuggestionInput] = Field(default_factory=list, max_length=10)
    services: list[DiscoverabilityItemInput] | None = Field(default=None, max_length=30)
    specialties: list[DiscoverabilityItemInput] | None = Field(default=None, max_length=30)


class BusinessPresenceUpdateRequest(BaseModel):
    whatsapp_phone: str | None = None
    website_url: str | None = None
    social_links: dict[str, str] = Field(default_factory=dict)
    price_range: PriceRange | None = None
    payment_methods: list[str] = Field(default_factory=list, max_length=15)
    attributes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("whatsapp_phone")
    @classmethod
    def check_whatsapp(cls, v: str | None) -> str | None:
        return _opt_phone(v)

    @field_validator("website_url")
    @classmethod
    def check_website(cls, v: str | None) -> str | None:
        return _opt_url(v)

    @field_validator("social_links")
    @classmethod
    def check_socials(cls, v: dict[str, str]) -> dict[str, str]:
        cleaned: dict[str, str] = {}
        for k, url in v.items():
            if url.strip():
                validated = _opt_url(url)
                if validated:
                    cleaned[k.strip().lower()[:32]] = validated
        return cleaned

    @field_validator("payment_methods")
    @classmethod
    def check_payments(cls, v: list[str]) -> list[str]:
        allowed = {"cash", "upi", "card", "netbanking", "wallet"}
        return list(dict.fromkeys(m.strip().lower() for m in v if m.strip().lower() in allowed))


class CategoryAttributeResponse(BaseModel):
    id: UUID
    category_id: UUID
    key: str
    label_en: str
    label_te: str | None = None
    value_type: AttributeValueType
    options: list[str] | None = None
    is_filterable: bool
    is_required: bool
    validation_rules: dict[str, Any] = Field(default_factory=dict)
    is_active: bool
    sort_order: int


class CategoryAttributeCreateRequest(BaseModel):
    key: str = Field(min_length=2, max_length=64)
    label_en: str = Field(min_length=2, max_length=120)
    label_te: str | None = Field(default=None, max_length=120)
    value_type: AttributeValueType
    options: list[str] | None = None
    is_filterable: bool = True
    is_required: bool = False
    validation_rules: dict[str, Any] = Field(default_factory=dict)
    sort_order: int = 0


class CategoryAttributeUpdateRequest(BaseModel):
    label_en: str | None = Field(default=None, min_length=2, max_length=120)
    label_te: str | None = Field(default=None, max_length=120)
    options: list[str] | None = None
    is_filterable: bool | None = None
    is_required: bool | None = None
    validation_rules: dict[str, Any] | None = None
    is_active: bool | None = None
    sort_order: int | None = None


class AdminTagCreateRequest(BaseModel):
    name_en: str = Field(min_length=2, max_length=120)
    name_te: str | None = Field(default=None, max_length=120)
    transliterations: list[str] = Field(default_factory=list, max_length=10)
    category_id: UUID | None = None


class AdminTagModerateRequest(BaseModel):
    status: TagStatus
    is_active: bool | None = None
    name_te: str | None = Field(default=None, max_length=120)
    transliterations: list[str] | None = None


class OnboardingStateResponse(BaseModel):
    business: BusinessResponse
    service_areas: list[ServiceAreaResponse] = Field(default_factory=list)
    tags: list[BusinessTagResponse] = Field(default_factory=list)
    services: list[CatalogItemResponse] = Field(default_factory=list)
    specialties: list[CatalogItemResponse] = Field(default_factory=list)
    products: list[CatalogItemResponse] = Field(default_factory=list)
    hours: list[BusinessHourResponse] = Field(default_factory=list)
    media: list[MediaResponse] = Field(default_factory=list)
    category_attributes: list[CategoryAttributeResponse] = Field(default_factory=list)
