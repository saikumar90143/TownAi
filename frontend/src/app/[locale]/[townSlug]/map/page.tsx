import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { MapDiscoveryPanel } from "@/features/discovery/components/MapDiscoveryPanel";
import {
  fetchLiveTownAreas,
  liveAreaToDemoArea,
  liveResultToCardBusiness,
  resolveTown,
  searchTownLive,
} from "@/features/discovery/api";
import { getAreasForTown, searchTownBusinesses } from "@/features/discovery/demo-data";
import { isLocale, pickLocalized } from "@/lib/i18n";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; townSlug: string }>;
}): Promise<Metadata> {
  const { locale, townSlug } = await params;
  if (!isLocale(locale) || !(await resolveTown(townSlug))) return {};
  return {
    title: locale === "te" ? "మ్యాప్ అన్వేషణ" : "Map Discovery",
    alternates: {
      canonical: `/${locale}/${townSlug}/map`,
      languages: {
        en: `/en/${townSlug}/map`,
        te: `/te/${townSlug}/map`,
      },
    },
  };
}

export default async function TownMapPage({
  params,
}: {
  params: Promise<{ locale: string; townSlug: string }>;
}) {
  const { locale, townSlug } = await params;
  if (!isLocale(locale)) notFound();
  const town = await resolveTown(townSlug);
  if (!town) notFound();

  const liveAreas = town.isLive && town.id ? await fetchLiveTownAreas(town.id) : [];
  const areas =
    town.isLive && liveAreas.length > 0
      ? liveAreas.map((a) => liveAreaToDemoArea(a, townSlug))
      : getAreasForTown(townSlug);
  const areaSlugById = Object.fromEntries(liveAreas.map((a) => [a.id, a.slug]));
  const liveSearch = town.isLive ? await searchTownLive(townSlug, { pageSize: 50 }) : null;
  const businesses =
    town.isLive && liveSearch
      ? [...liveSearch.sponsored_results, ...liveSearch.organic_results].map((item) =>
          liveResultToCardBusiness(item, townSlug, areaSlugById),
        )
      : searchTownBusinesses(townSlug, {});

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
          {locale === "te" ? "మ్యాప్ ద్వారా అన్వేషించండి" : "Explore on Map"} —{" "}
          {pickLocalized(town.nameEn, town.nameTe, locale)}
        </h1>
        <p className="text-sm text-muted-foreground">
          {locale === "te"
            ? "సమీప వ్యాపారాలను చూడటానికి లొకేషన్ అనుమతి ఇవ్వండి లేదా ప్రాంతాన్ని ఎంచుకోండి."
            : "Enable location permission or choose an area manually to browse local pins and directions."}
        </p>
      </header>

      <MapDiscoveryPanel
        locale={locale}
        townSlug={townSlug}
        areas={areas}
        businesses={businesses}
      />
    </div>
  );
}
