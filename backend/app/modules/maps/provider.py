from typing import Any, Protocol

import httpx
import structlog

from app.core.config import Settings
from app.modules.maps.schemas import PlaceSearchResult, ReverseGeocodeResponse

logger = structlog.get_logger(__name__)


class MapProvider(Protocol):
    """Replaceable map geocoding & place-search provider interface."""

    name: str

    async def search_places(
        self,
        query: str,
        *,
        bias_lat: float | None = None,
        bias_lng: float | None = None,
        limit: int = 5,
    ) -> list[PlaceSearchResult]: ...

    async def reverse_geocode(self, lat: float, lng: float) -> ReverseGeocodeResponse | None: ...


class NominatimMapProvider:
    """OpenStreetMap Nominatim provider (zero-key local/fallback geocoding)."""

    name = "nominatim"
    BASE_URL = "https://nominatim.openstreetmap.org"

    def __init__(self, timeout_seconds: float = 4.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def search_places(
        self,
        query: str,
        *,
        bias_lat: float | None = None,
        bias_lng: float | None = None,
        limit: int = 5,
    ) -> list[PlaceSearchResult]:
        params: dict[str, Any] = {
            "q": query,
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": min(max(limit, 1), 10),
        }
        if bias_lat is not None and bias_lng is not None:
            delta = 0.25
            params["viewbox"] = (
                f"{bias_lng - delta},{bias_lat + delta},{bias_lng + delta},{bias_lat - delta}"
            )
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            headers={"User-Agent": "TownPulse/1.0 (hyperlocal-discovery)"},
        ) as client:
            resp = await client.get(f"{self.BASE_URL}/search", params=params)
            resp.raise_for_status()
            rows = resp.json()

        results: list[PlaceSearchResult] = []
        for row in rows:
            try:
                lat = float(row["lat"])
                lng = float(row["lon"])
            except (KeyError, ValueError, TypeError):
                continue
            addr = row.get("address") or {}
            road = addr.get("road") or addr.get("neighbourhood") or addr.get("suburb")
            landmark = addr.get("amenity") or addr.get("building") or addr.get("shop")
            results.append(
                PlaceSearchResult(
                    display_name=str(row.get("display_name", ""))[:300],
                    address_line=str(road)[:250] if road else None,
                    landmark=str(landmark)[:160] if landmark else None,
                    lat=lat,
                    lng=lng,
                    provider=self.name,
                )
            )
        return results

    async def reverse_geocode(self, lat: float, lng: float) -> ReverseGeocodeResponse | None:
        params: dict[str, str | int | float] = {
            "lat": lat,
            "lon": lng,
            "format": "jsonv2",
            "addressdetails": 1,
        }
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            headers={"User-Agent": "TownPulse/1.0 (hyperlocal-discovery)"},
        ) as client:
            resp = await client.get(f"{self.BASE_URL}/reverse", params=params)
            resp.raise_for_status()
            data = resp.json()

        if not isinstance(data, dict) or data.get("error"):
            return None
        addr = data.get("address") or {}
        parts = [
            addr.get("house_number"),
            addr.get("road"),
            addr.get("neighbourhood") or addr.get("suburb"),
            addr.get("town") or addr.get("city") or addr.get("village"),
        ]
        address_line = ", ".join(str(p) for p in parts if p) or None
        landmark = addr.get("amenity") or addr.get("building") or addr.get("shop")
        return ReverseGeocodeResponse(
            provider=self.name,
            fallback_manual=False,
            display_name=str(data.get("display_name", ""))[:300] or None,
            address_line=address_line[:300] if address_line else None,
            landmark=str(landmark)[:160] if landmark else None,
            pincode=str(addr.get("postcode"))[:16] if addr.get("postcode") else None,
            lat=lat,
            lng=lng,
        )


class GoogleMapsProvider:
    """Google Maps Geocoding API provider (server-side key only)."""

    name = "google"
    BASE_URL = "https://maps.googleapis.com/maps/api/geocode/json"

    def __init__(self, api_key: str, timeout_seconds: float = 4.0) -> None:
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds

    async def search_places(
        self,
        query: str,
        *,
        bias_lat: float | None = None,
        bias_lng: float | None = None,
        limit: int = 5,
    ) -> list[PlaceSearchResult]:
        params: dict[str, Any] = {"address": query, "key": self.api_key, "region": "in"}
        if bias_lat is not None and bias_lng is not None:
            delta = 0.25
            params["bounds"] = (
                f"{bias_lat - delta},{bias_lng - delta}|{bias_lat + delta},{bias_lng + delta}"
            )
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.get(self.BASE_URL, params=params)
            resp.raise_for_status()
            payload = resp.json()

        results: list[PlaceSearchResult] = []
        for item in (payload.get("results") or [])[:limit]:
            loc = (item.get("geometry") or {}).get("location") or {}
            if "lat" not in loc or "lng" not in loc:
                continue
            formatted = str(item.get("formatted_address", ""))[:300]
            results.append(
                PlaceSearchResult(
                    display_name=formatted,
                    address_line=formatted,
                    landmark=None,
                    lat=float(loc["lat"]),
                    lng=float(loc["lng"]),
                    provider=self.name,
                )
            )
        return results

    async def reverse_geocode(self, lat: float, lng: float) -> ReverseGeocodeResponse | None:
        params = {"latlng": f"{lat},{lng}", "key": self.api_key}
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.get(self.BASE_URL, params=params)
            resp.raise_for_status()
            payload = resp.json()

        items = payload.get("results") or []
        if not items:
            return None
        first = items[0]
        formatted = str(first.get("formatted_address", ""))[:300]
        pincode: str | None = None
        for comp in first.get("address_components") or []:
            if "postal_code" in (comp.get("types") or []):
                pincode = str(comp.get("long_name"))[:16]
                break
        return ReverseGeocodeResponse(
            provider=self.name,
            fallback_manual=False,
            display_name=formatted or None,
            address_line=formatted or None,
            landmark=None,
            pincode=pincode,
            lat=lat,
            lng=lng,
        )


class MapplsMapProvider:
    """Mappls (MapmyIndia) Geocoding API provider (server-side key only)."""

    name = "mappls"
    REV_URL = "https://apis.mappls.com/advancedmaps/v1"
    SEARCH_URL = "https://atlas.mappls.com/api/places/search/json"

    def __init__(self, api_key: str, timeout_seconds: float = 4.0) -> None:
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds

    async def search_places(
        self,
        query: str,
        *,
        bias_lat: float | None = None,
        bias_lng: float | None = None,
        limit: int = 5,
    ) -> list[PlaceSearchResult]:
        params: dict[str, Any] = {"query": query}
        if bias_lat is not None and bias_lng is not None:
            params["location"] = f"{bias_lat},{bias_lng}"
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            headers={"Authorization": f"Bearer {self.api_key}"},
        ) as client:
            resp = await client.get(self.SEARCH_URL, params=params)
            resp.raise_for_status()
            payload = resp.json()

        results: list[PlaceSearchResult] = []
        for item in (payload.get("suggestedLocations") or [])[:limit]:
            if "latitude" not in item or "longitude" not in item:
                continue
            name = str(item.get("placeName", ""))
            addr = str(item.get("placeAddress", ""))
            display = f"{name}, {addr}".strip(", ")[:300]
            results.append(
                PlaceSearchResult(
                    display_name=display,
                    address_line=addr[:250] or None,
                    landmark=name[:160] or None,
                    lat=float(item["latitude"]),
                    lng=float(item["longitude"]),
                    provider=self.name,
                )
            )
        return results

    async def reverse_geocode(self, lat: float, lng: float) -> ReverseGeocodeResponse | None:
        url = f"{self.REV_URL}/{self.api_key}/rev_geocode"
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.get(url, params={"lat": lat, "lng": lng})
            resp.raise_for_status()
            payload = resp.json()

        items = payload.get("results") or []
        if not items:
            return None
        first = items[0]
        formatted = str(first.get("formatted_address", ""))[:300]
        return ReverseGeocodeResponse(
            provider=self.name,
            fallback_manual=False,
            display_name=formatted or None,
            address_line=formatted or None,
            landmark=str(first.get("poi"))[:160] if first.get("poi") else None,
            pincode=str(first.get("pincode"))[:16] if first.get("pincode") else None,
            lat=lat,
            lng=lng,
        )


def build_map_provider(settings: Settings) -> MapProvider:
    if settings.map_provider == "google" and settings.map_api_key:
        return GoogleMapsProvider(
            api_key=settings.map_api_key, timeout_seconds=settings.map_timeout_seconds
        )
    if settings.map_provider == "mappls" and settings.map_api_key:
        return MapplsMapProvider(
            api_key=settings.map_api_key, timeout_seconds=settings.map_timeout_seconds
        )
    if settings.map_provider != "nominatim" and not settings.map_api_key:
        logger.warning(
            "map_provider_key_missing_fallback",
            configured_provider=settings.map_provider,
            fallback="nominatim",
        )
    return NominatimMapProvider(timeout_seconds=settings.map_timeout_seconds)
