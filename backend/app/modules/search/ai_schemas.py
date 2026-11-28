from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.search.schemas import SearchResponseData

DetectedLanguage = Literal["en", "te", "te-Latn"]

# Strict allowlist of preference attributes an AI model may emit
ALLOWED_ATTRIBUTE_KEYS: frozenset[str] = frozenset(
    {
        "parking",
        "family_friendly",
        "ladies_only",
        "emergency_24x7",
        "home_delivery",
        "ac",
    }
)


class ExtractedSearchIntent(BaseModel):
    """Strict schema for AI-extracted search intent. Forbids unknown fields and raw SQL."""

    model_config = ConfigDict(extra="forbid")

    keywords: str | None = Field(default=None, max_length=100)
    category_slug: str | None = Field(default=None, max_length=80)
    area_or_landmark: str | None = Field(default=None, max_length=100)
    min_price_rupees: int | None = Field(default=None, ge=0, le=500_000)
    max_price_rupees: int | None = Field(default=None, ge=1, le=500_000)
    open_now: bool = False
    verified_only: bool = False
    attributes: dict[str, bool] = Field(default_factory=dict)
    sort: Literal["relevance", "distance", "newest", "freshness"] = "relevance"
    needs_clarification: bool = False
    clarification_question: str | None = Field(default=None, max_length=240)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)

    @field_validator("attributes")
    @classmethod
    def restrict_allowed_attributes(cls, v: dict[str, bool]) -> dict[str, bool]:
        disallowed = set(v.keys()) - ALLOWED_ATTRIBUTE_KEYS
        if disallowed:
            raise ValueError(f"Disallowed filter attribute(s): {sorted(disallowed)}")
        return v

    @field_validator("keywords", "area_or_landmark", "category_slug", mode="before")
    @classmethod
    def clean_optional_str(cls, v: object) -> object:
        if isinstance(v, str):
            cleaned = v.strip()
            return cleaned if cleaned else None
        return v


class AISearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=300)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    radius_m: float | None = Field(default=None, ge=100.0, le=25000.0)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=50)


class AISearchResponseData(BaseModel):
    detected_language: DetectedLanguage
    prompt_version: str
    fallback_used: bool
    intent: ExtractedSearchIntent
    clarification_question: str | None = None
    ai_summary: str | None = None
    results: SearchResponseData
