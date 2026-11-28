"use client";

import { useState } from "react";
import Link from "next/link";
import { BadgeCheck, LocateFixed, MapPin, Navigation } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { DemoArea, DemoBusiness } from "@/features/discovery/demo-data";
import { type Locale, pickLocalized } from "@/lib/i18n";

interface MapDiscoveryPanelProps {
  locale: Locale;
  townSlug: string;
  areas: readonly DemoArea[];
  businesses: readonly DemoBusiness[];
}

type GeoState = "idle" | "granted" | "denied" | "unavailable";

export function MapDiscoveryPanel({ locale, townSlug, areas, businesses }: MapDiscoveryPanelProps) {
  const [geoState, setGeoState] = useState<GeoState>("idle");
  const [userCoords, setUserCoords] = useState<{ lat: number; lng: number } | null>(null);
  const [selectedArea, setSelectedArea] = useState<string>("");
  const [activeSlug, setActiveSlug] = useState<string>(businesses[0]?.slug ?? "");

  const visible = selectedArea ? businesses.filter((b) => b.areaSlug === selectedArea) : businesses;
  const activeBiz = visible.find((b) => b.slug === activeSlug) ?? visible[0];

  function requestLocation() {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setGeoState("unavailable");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setUserCoords({ lat: pos.coords.latitude, lng: pos.coords.longitude });
        setGeoState("granted");
      },
      () => {
        setGeoState("denied");
      },
      { timeout: 8000 }
    );
  }

  const mapCenter = activeBiz?.location ?? { lat: 17.7265, lng: 79.152 };
  const bbox = `${mapCenter.lng - 0.015},${mapCenter.lat - 0.01},${mapCenter.lng + 0.015},${mapCenter.lat + 0.01}`;
  const osmEmbedUrl = `https://www.openstreetmap.org/export/embed.html?bbox=${encodeURIComponent(bbox)}&layer=mapnik&marker=${mapCenter.lat},${mapCenter.lng}`;

  return (
    <div className="space-y-4">
      {/* Location Permission + Manual Area Fallback Bar */}
      <Card className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" variant="outline" size="sm" onClick={requestLocation}>
            <LocateFixed className="h-4 w-4 text-primary" aria-hidden="true" />
            {locale === "te" ? "నా లొకేషన్ ఉపయోగించు" : "Use my location"}
          </Button>
          <select
            aria-label={locale === "te" ? "ప్రాంతం ఎంచుకోండి" : "Select area manually"}
            value={selectedArea}
            onChange={(e) => setSelectedArea(e.target.value)}
            className="min-h-9 rounded-lg border border-border bg-background px-3 text-xs font-medium"
          >
            <option value="">
              {locale === "te" ? "అన్ని ప్రాంతాలు (మాన్యువల్)" : "All areas (manual fallback)"}
            </option>
            {areas.map((a) => (
              <option key={a.slug} value={a.slug}>
                {pickLocalized(a.nameEn, a.nameTe, locale)}
              </option>
            ))}
          </select>
        </div>

        <p className="text-xs text-muted-foreground" role="status">
          {geoState === "granted" && userCoords
            ? `Location active (${userCoords.lat.toFixed(4)}, ${userCoords.lng.toFixed(4)})`
            : geoState === "denied"
              ? "Location permission denied — using manual area selection."
              : geoState === "unavailable"
                ? "Browser geolocation unavailable — select an area manually."
                : "Grant location or select an area to explore nearby pins."}
        </p>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        {/* Pin List */}
        <div className="space-y-2.5 lg:max-h-[460px] lg:overflow-y-auto">
          {visible.map((biz) => {
            const isSelected = activeBiz?.slug === biz.slug;
            const directionsUrl = `https://www.google.com/maps/dir/?api=1&destination=${biz.location.lat},${biz.location.lng}`;
            return (
              <Card
                key={biz.slug}
                className={`p-3.5 transition-colors ${isSelected ? "border-primary bg-teal-50/40" : ""}`}
              >
                <button
                  type="button"
                  onClick={() => setActiveSlug(biz.slug)}
                  className="w-full text-left"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-foreground">
                      {pickLocalized(biz.nameEn, biz.nameTe, locale)}
                    </span>
                    {biz.isVerified ? (
                      <Badge variant="verified">
                        <BadgeCheck className="h-3 w-3" aria-hidden="true" />
                      </Badge>
                    ) : null}
                  </div>
                  <p className="mt-1 flex items-center gap-1 text-xs text-muted-foreground">
                    <MapPin className="h-3 w-3 shrink-0" aria-hidden="true" />
                    {pickLocalized(biz.landmarkEn, biz.landmarkTe, locale)}
                  </p>
                </button>
                <div className="mt-2.5 flex gap-2">
                  <a
                    href={directionsUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className={buttonVariants({
                      variant: "outline",
                      size: "sm",
                      className: "flex-1",
                    })}
                  >
                    <Navigation className="h-3.5 w-3.5" aria-hidden="true" />
                    Directions
                  </a>
                  <Link
                    href={`/${locale}/${townSlug}/b/${biz.slug}`}
                    className={buttonVariants({ size: "sm", className: "flex-1" })}
                  >
                    Profile
                  </Link>
                </div>
              </Card>
            );
          })}
        </div>

        {/* OpenStreetMap Preview */}
        <Card className="overflow-hidden lg:col-span-2">
          <iframe
            title="Town business locations map"
            src={osmEmbedUrl}
            className="h-[360px] w-full border-0 lg:h-[460px]"
            loading="lazy"
          />
        </Card>
      </div>
    </div>
  );
}
