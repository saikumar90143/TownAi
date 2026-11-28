from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class CategoryAttributeDTO(BaseModel):
    key: str
    label_en: str
    label_te: str | None = None
    value_type: str
    options: list[str] | None = None
    is_filterable: bool


class CategoryTreeNode(BaseModel):
    id: UUID
    slug: str
    name_en: str
    name_te: str | None = None
    icon_name: str | None = None
    business_count: int = 0
    attributes: list[CategoryAttributeDTO] = Field(default_factory=list)
    children: list["CategoryTreeNode"] = Field(default_factory=list)


class SearchQueryParams(BaseModel):
    q: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=80)
    area: str | None = Field(default=None, max_length=80)
    landmark: str | None = Field(default=None, max_length=120)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    radius_m: float | None = Field(default=None, ge=100.0, le=25000.0)
    min_price_paise: int | None = Field(default=None, ge=0)
    max_price_paise: int | None = Field(default=None, ge=0)
    verified_only: bool = False
    open_now: bool = False
    attributes: dict[str, Any] = Field(default_factory=dict)
    sort: Literal["relevance", "distance", "newest", "freshness"] = "relevance"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def validate_combinations(self) -> "SearchQueryParams":
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Both lat and lng must be provided together.")
        if self.radius_m is not None and self.lat is None:
            raise ValueError("radius_m requires both lat and lng.")
        if self.sort == "distance" and self.lat is None:
            raise ValueError("sort='distance' requires both lat and lng.")
        if (
            self.min_price_paise is not None
            and self.max_price_paise is not None
            and self.min_price_paise > self.max_price_paise
        ):
            raise ValueError("min_price_paise cannot exceed max_price_paise.")
        return self


class SearchResultItem(BaseModel):
    id: UUID
    slug: str
    name_en: str
    name_te: str | None = None
    short_description_en: str | None = None
    short_description_te: str | None = None
    landmark_en: str | None = None
    landmark_te: str | None = None
    area_id: UUID | None = None
    primary_phone: str | None = None
    whatsapp_phone: str | None = None
    website_url: str | None = None
    price_range: str | None = None
    logo_url: str | None = None
    cover_url: str | None = None
    is_verified: bool
    is_open_now: bool | None = None
    completeness_score: int
    freshness_status: Literal["fresh", "aging", "stale"]
    distance_meters: float | None = None
    relevance_score: float | None = None
    is_sponsored: bool = False
    sponsored_label: str | None = None
    placement_position: int | None = None
    campaign_id: UUID | None = None
    placement_id: UUID | None = None
    updated_at: datetime


class PaginationMeta(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int
    has_next: bool


class SearchMetadata(BaseModel):
    town_slug: str
    resolved_category_id: UUID | None = None
    resolved_subcategory_id: UUID | None = None
    sponsored_count: int = 0
    query_language: str = "en"


class SearchResponseData(BaseModel):
    sponsored_results: list[SearchResultItem] = Field(default_factory=list)
    organic_results: list[SearchResultItem] = Field(default_factory=list)
    # Backward-compatible aliases
    sponsored: list[SearchResultItem] = Field(default_factory=list)
    items: list[SearchResultItem] = Field(default_factory=list)
    pagination: PaginationMeta
    search_metadata: SearchMetadata | None = None


class SearchSuggestionItem(BaseModel):
    type: Literal["business", "category", "tag"]
    label_en: str
    label_te: str | None = None
    slug: str
