from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.listings.models import OfferStatus, VerificationMethod, VerificationStatus
from app.modules.moderation.models import ReportStatus, ReportTargetType, ReviewStatus


class ReviewCreateRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1500)


class ReviewUpdateRequest(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1500)


class ReviewResponse(BaseModel):
    id: UUID
    business_id: UUID
    author_user_id: UUID
    rating: int
    comment: str | None = None
    status: ReviewStatus
    created_at: datetime
    updated_at: datetime


class PublicReviewsSummaryResponse(BaseModel):
    average_rating: float | None = None
    review_count: int
    reviews: list[ReviewResponse]


class ReviewModerationRequest(BaseModel):
    decision: Literal["publish", "hide", "reject"]
    reason: str | None = Field(default=None, max_length=500)


class OfferModerationRequest(BaseModel):
    decision: Literal["approve", "pause"]
    reason: str | None = Field(default=None, max_length=500)


class PublicOfferResponse(BaseModel):
    id: UUID
    business_id: UUID
    business_slug: str
    business_name_en: str
    business_name_te: str | None = None
    title_en: str
    title_te: str | None = None
    description_en: str | None = None
    description_te: str | None = None
    status: OfferStatus
    starts_at: datetime
    ends_at: datetime


class ReportCreateRequest(BaseModel):
    target_type: ReportTargetType
    target_id: UUID
    business_id: UUID | None = None
    reason_code: Literal[
        "wrong_phone",
        "permanently_closed",
        "wrong_location",
        "incorrect_hours",
        "duplicate",
        "inappropriate_content",
        "other",
    ]
    description: str | None = Field(default=None, max_length=1000)


class ReportResponse(BaseModel):
    id: UUID
    town_id: UUID
    target_type: ReportTargetType
    target_id: UUID
    business_id: UUID | None = None
    reason_code: str
    description: str | None = None
    status: ReportStatus
    created_at: datetime


class ReportResolveRequest(BaseModel):
    status: Literal["resolved", "dismissed"]
    notes: str | None = Field(default=None, max_length=500)


class VerificationRecordResponse(BaseModel):
    id: UUID
    business_id: UUID
    verification_method: VerificationMethod
    status: VerificationStatus
    proof_storage_key: str | None = None
    notes: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime


class VerificationDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    notes: str | None = Field(default=None, max_length=500)


class DuplicateCandidateResponse(BaseModel):
    business_id: UUID
    slug: str
    name_en: str
    primary_phone: str | None = None
    match_reason: str
    distance_meters: float | None = None


class MapPinResponse(BaseModel):
    id: UUID
    slug: str
    name_en: str
    name_te: str | None = None
    lat: float
    lng: float
    is_verified: bool
    landmark_en: str | None = None
    directions_url: str
