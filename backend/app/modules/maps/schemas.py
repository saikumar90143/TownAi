from pydantic import BaseModel, Field


class PlaceSearchResult(BaseModel):
    display_name: str
    address_line: str | None = None
    landmark: str | None = None
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    provider: str


class PlaceSearchResponse(BaseModel):
    provider: str
    fallback_manual: bool = False
    results: list[PlaceSearchResult] = Field(default_factory=list)


class ReverseGeocodeResponse(BaseModel):
    provider: str
    fallback_manual: bool = False
    display_name: str | None = None
    address_line: str | None = None
    landmark: str | None = None
    pincode: str | None = None
    lat: float
    lng: float


class PointValidationResponse(BaseModel):
    valid: bool
    distance_km: float | None = None
    max_radius_km: float | None = None
    message: str
