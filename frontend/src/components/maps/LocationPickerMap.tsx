"use client";

import "leaflet/dist/leaflet.css";

import { useCallback, useEffect, useRef, useState } from "react";
import { Crosshair, Loader2, MapPin, Search, AlertTriangle, CheckCircle2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  merchantFetch,
  type PlaceSearchResponse,
  type PlaceSearchResult,
  type PointValidationResponse,
  type ReverseGeocodeResponse,
} from "@/features/merchant/api";

interface LocationPickerMapProps {
  townId: string;
  value: { lat: number; lng: number } | null;
  defaultCenter?: { lat: number; lng: number };
  onChange: (coords: { lat: number; lng: number }) => void;
  onAddressDetected?: (info: { addressLine?: string; landmark?: string }) => void;
  onValidationChange?: (valid: boolean) => void;
}

const DEFAULT_CENTER = { lat: 17.7265, lng: 79.152 };

export function LocationPickerMap({
  townId,
  value,
  defaultCenter = DEFAULT_CENTER,
  onChange,
  onAddressDetected,
  onValidationChange,
}: LocationPickerMapProps) {
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<import("leaflet").Map | null>(null);
  const markerRef = useRef<import("leaflet").Marker | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [results, setResults] = useState<PlaceSearchResult[]>([]);
  const [fallbackManual, setFallbackManual] = useState(false);
  const [locating, setLocating] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);
  const [detectedAddress, setDetectedAddress] = useState<string | null>(null);
  const [validation, setValidation] = useState<PointValidationResponse | null>(null);

  const inspectCoordinates = useCallback(
    async (lat: number, lng: number) => {
      try {
        const [rev, check] = await Promise.all([
          merchantFetch<ReverseGeocodeResponse>(`/maps/reverse-geocode?lat=${lat}&lng=${lng}`),
          townId
            ? merchantFetch<PointValidationResponse>(
                `/maps/towns/${townId}/validate-point?lat=${lat}&lng=${lng}`
              )
            : Promise.resolve(null),
        ]);
        if (rev.fallback_manual) {
          setFallbackManual(true);
          setDetectedAddress(null);
        } else {
          setFallbackManual(false);
          setDetectedAddress(rev.display_name || rev.address_line || null);
          onAddressDetected?.({
            addressLine: rev.address_line || undefined,
            landmark: rev.landmark || undefined,
          });
        }
        if (check) {
          setValidation(check);
          onValidationChange?.(check.valid);
        }
      } catch {
        setFallbackManual(true);
      }
    },
    [townId, onAddressDetected, onValidationChange]
  );

  const selectPoint = useCallback(
    (lat: number, lng: number, pan = true) => {
      const rounded = { lat: Number(lat.toFixed(6)), lng: Number(lng.toFixed(6)) };
      onChange(rounded);
      if (markerRef.current) {
        markerRef.current.setLatLng([rounded.lat, rounded.lng]);
      }
      if (pan && mapRef.current) {
        mapRef.current.setView([rounded.lat, rounded.lng], Math.max(mapRef.current.getZoom(), 15));
      }
      void inspectCoordinates(rounded.lat, rounded.lng);
    },
    [onChange, inspectCoordinates]
  );

  // Initialize Leaflet map client-side
  useEffect(() => {
    let cancelled = false;
    async function initMap() {
      if (!mapContainerRef.current || mapRef.current) return;
      const L = await import("leaflet");
      if (cancelled || !mapContainerRef.current) return;

      const start = value ?? defaultCenter;
      const map = L.map(mapContainerRef.current, {
        center: [start.lat, start.lng],
        zoom: value ? 15 : 13,
      });

      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 19,
      }).addTo(map);

      const pinIcon = L.divIcon({
        className: "tp-map-pin",
        html: `<div style="width:28px;height:28px;border-radius:9999px;background:#0f766e;border:3px solid #ffffff;box-shadow:0 2px 8px rgba(0,0,0,0.35);display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700;font-size:13px;">●</div>`,
        iconSize: [28, 28],
        iconAnchor: [14, 14],
      });

      const marker = L.marker([start.lat, start.lng], {
        draggable: true,
        icon: pinIcon,
      }).addTo(map);

      marker.on("dragend", () => {
        const pos = marker.getLatLng();
        selectPoint(pos.lat, pos.lng, false);
      });

      map.on("click", (ev: import("leaflet").LeafletMouseEvent) => {
        selectPoint(ev.latlng.lat, ev.latlng.lng, false);
      });

      mapRef.current = map;
      markerRef.current = marker;
    }

    void initMap();
    return () => {
      cancelled = true;
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
        markerRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleSearch() {
    if (searchQuery.trim().length < 2) return;
    setSearching(true);
    setGeoError(null);
    try {
      const qs = new URLSearchParams({ q: searchQuery.trim(), limit: "5" });
      if (townId) qs.set("town_id", townId);
      const data = await merchantFetch<PlaceSearchResponse>(`/maps/search?${qs.toString()}`);
      setResults(data.results);
      setFallbackManual(data.fallback_manual);
    } catch {
      setFallbackManual(true);
      setResults([]);
    } finally {
      setSearching(false);
    }
  }

  function handleDetectLocation() {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setGeoError("Browser location is not supported on this device.");
      return;
    }
    setLocating(true);
    setGeoError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocating(false);
        selectPoint(pos.coords.latitude, pos.coords.longitude, true);
      },
      () => {
        setLocating(false);
        setGeoError("Location permission denied. Search or drag the pin on the map instead.");
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row">
        <div className="relative flex-1">
          <Input
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                void handleSearch();
              }
            }}
            placeholder="Search by business name, street, or landmark..."
            aria-label="Search map location"
          />
        </div>
        <Button
          type="button"
          variant="outline"
          onClick={() => void handleSearch()}
          disabled={searching}
        >
          {searching ? (
            <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
          ) : (
            <Search className="mr-1.5 h-4 w-4" />
          )}
          Search
        </Button>
        <Button type="button" variant="outline" onClick={handleDetectLocation} disabled={locating}>
          {locating ? (
            <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
          ) : (
            <Crosshair className="mr-1.5 h-4 w-4" />
          )}
          Use Current Location
        </Button>
      </div>

      {results.length > 0 && (
        <ul className="divide-y rounded-lg border border-slate-200 bg-white text-sm shadow-sm">
          {results.map((r, idx) => (
            <li key={`${r.lat}-${r.lng}-${idx}`}>
              <button
                type="button"
                className="flex w-full items-start gap-2 px-3 py-2 text-left hover:bg-teal-50"
                onClick={() => {
                  selectPoint(r.lat, r.lng, true);
                  setResults([]);
                  setSearchQuery(r.display_name);
                }}
              >
                <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" />
                <span className="text-slate-700">{r.display_name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {geoError && (
        <p className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">{geoError}</p>
      )}
      {fallbackManual && (
        <p className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">
          Map geocoding is temporarily unavailable. You can still drag the pin and enter your street
          address manually below.
        </p>
      )}

      <div
        ref={mapContainerRef}
        className="h-64 w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-100 sm:h-72"
        aria-label="Interactive business location map"
      />

      <div className="flex flex-col gap-1.5 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-medium text-slate-900">
            {value
              ? `Selected Pin: ${value.lat.toFixed(5)}, ${value.lng.toFixed(5)}`
              : "Click on the map or drag the marker to confirm your business location"}
          </span>
          {validation && (
            <span
              className={`inline-flex items-center gap-1 font-medium ${
                validation.valid ? "text-emerald-700" : "text-red-700"
              }`}
            >
              {validation.valid ? (
                <CheckCircle2 className="h-3.5 w-3.5" />
              ) : (
                <AlertTriangle className="h-3.5 w-3.5" />
              )}
              {validation.message}
            </span>
          )}
        </div>
        {detectedAddress && (
          <p className="text-slate-600">
            <span className="font-medium">Detected address:</span> {detectedAddress}
          </p>
        )}
      </div>
    </div>
  );
}
