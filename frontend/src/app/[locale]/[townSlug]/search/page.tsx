import { Suspense } from "react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Sparkles } from "lucide-react";

import { EmptyState } from "@/components/ui/empty-state";
import { Pagination } from "@/components/ui/pagination";
import { AISearchSkeleton } from "@/features/discovery/components/AISearchSkeleton";
import { BusinessCard } from "@/features/discovery/components/BusinessCard";
import { FilterBar } from "@/features/discovery/components/FilterBar";
import { SearchBar } from "@/features/discovery/components/SearchBar";
import { SponsoredResultsSection } from "@/features/discovery/components/SponsoredResultsSection";
import {
  fetchLiveTownAreas,
  liveAreaToDemoArea,
  liveResultToCardBusiness,
  resolveTown,
  searchTownAI,
  searchTownLive,
  type ResolvedTown,
} from "@/features/discovery/api";
import {
  getAreasForTown,
  searchTownBusinesses,
  type DemoArea,
} from "@/features/discovery/demo-data";
import { getDictionary, isLocale, pickLocalized, type Locale } from "@/lib/i18n";

const PAGE_SIZE = 12;

interface SearchParamsShape {
  q?: string;
  category?: string;
  area?: string;
  verified?: string;
  openNow?: string;
  sort?: string;
  page?: string;
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; townSlug: string }>;
}): Promise<Metadata> {
  const { locale, townSlug } = await params;
  if (!isLocale(locale) || !(await resolveTown(townSlug))) return {};
  const dict = getDictionary(locale);
  return {
    title: dict.nav.search,
    robots: { index: false, follow: true },
    alternates: {
      canonical: `/${locale}/${townSlug}/search`,
      languages: {
        en: `/en/${townSlug}/search`,
        te: `/te/${townSlug}/search`,
      },
    },
  };
}

async function SearchResultsStream({
  locale,
  townSlug,
  town,
  areas,
  areaSlugById,
  areaBySlug,
  sp,
}: {
  locale: Locale;
  townSlug: string;
  town: ResolvedTown;
  areas: readonly DemoArea[];
  areaSlugById: Record<string, string>;
  areaBySlug: Record<string, string>;
  sp: SearchParamsShape;
}) {
  const dict = getDictionary(locale);
  const requestedPage = Math.max(1, Number.parseInt(sp.page ?? "1", 10) || 1);
  const useAISearch = Boolean(
    town.isLive && sp.q?.trim() && !sp.category && !sp.area && sp.sort !== "newest"
  );
  const aiRes = useAISearch
    ? await searchTownAI(townSlug, {
        query: sp.q!.trim(),
        page: requestedPage,
        pageSize: PAGE_SIZE,
      })
    : null;
  const live = aiRes
    ? aiRes.results
    : town.isLive
      ? await searchTownLive(townSlug, {
          q: sp.q,
          category: sp.category,
          area: sp.area,
          verified: sp.verified === "true",
          openNow: sp.openNow === "true",
          sort: sp.sort === "newest" ? "newest" : "relevance",
          page: requestedPage,
          pageSize: PAGE_SIZE,
        })
      : null;

  const sponsoredResults = live?.sponsored_results ?? [];
  const allDemoResults = town.isLive
    ? []
    : searchTownBusinesses(townSlug, {
        q: sp.q,
        category: sp.category,
        area: sp.area,
        verified: sp.verified === "true",
        openNow: sp.openNow === "true",
        sort: sp.sort === "newest" ? "newest" : "recommended",
      });

  const totalCount = live ? live.pagination.total_items : allDemoResults.length;
  const totalPages = live
    ? Math.max(1, live.pagination.total_pages)
    : Math.max(1, Math.ceil(allDemoResults.length / PAGE_SIZE));
  const currentPage = Math.min(totalPages, requestedPage);
  const results = live
    ? live.organic_results.map((item) => liveResultToCardBusiness(item, townSlug, areaSlugById))
    : allDemoResults.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);

  return (
    <div className="space-y-6">
      <Suspense fallback={null}>
        <FilterBar locale={locale} areas={areas} totalResults={totalCount} />
      </Suspense>

      {aiRes?.ai_summary ? (
        <div className="rounded-xl border border-teal-200 bg-gradient-to-r from-teal-50/90 via-white to-teal-50/50 p-4 text-sm text-teal-950 shadow-xs">
          <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-teal-700">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            AI Recommendation (based on live menus &amp; listings)
          </p>
          <p className="mt-1.5 leading-relaxed">{aiRes.ai_summary}</p>
        </div>
      ) : null}

      {sponsoredResults.length > 0 ? (
        <SponsoredResultsSection locale={locale} townSlug={townSlug} items={sponsoredResults} />
      ) : null}

      {results.length > 0 ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {results.map((biz) => (
            <BusinessCard
              key={biz.slug}
              business={biz}
              locale={locale}
              areaName={areaBySlug[biz.areaSlug]}
            />
          ))}
        </div>
      ) : sponsoredResults.length === 0 ? (
        <EmptyState
          title={dict.states.emptyTitle}
          description={dict.states.emptyDesc}
          actionHref={`/${locale}/${townSlug}/search`}
          actionLabel={dict.filters.reset}
        />
      ) : null}

      <Pagination
        currentPage={currentPage}
        totalPages={totalPages}
        basePath={`/${locale}/${townSlug}/search`}
        queryParams={{
          q: sp.q,
          category: sp.category,
          area: sp.area,
          verified: sp.verified,
          openNow: sp.openNow,
          sort: sp.sort,
        }}
      />
    </div>
  );
}

export default async function SearchResultsPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; townSlug: string }>;
  searchParams: Promise<SearchParamsShape>;
}) {
  const { locale, townSlug } = await params;
  const sp = await searchParams;
  if (!isLocale(locale)) notFound();
  const town = await resolveTown(townSlug);
  if (!town) notFound();

  const dict = getDictionary(locale);
  const liveAreas = town.isLive && town.id ? await fetchLiveTownAreas(town.id) : [];
  const areas =
    town.isLive && liveAreas.length > 0
      ? liveAreas.map((a) => liveAreaToDemoArea(a, townSlug))
      : getAreasForTown(townSlug);
  const areaSlugById = Object.fromEntries(liveAreas.map((a) => [a.id, a.slug]));
  const areaBySlug = Object.fromEntries(
    areas.map((a) => [a.slug, pickLocalized(a.nameEn, a.nameTe, locale)])
  );

  const suspenseKey = JSON.stringify(sp);

  return (
    <div className="space-y-6">
      <header className="space-y-4">
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
          {dict.nav.search} — {pickLocalized(town.nameEn, town.nameTe, locale)}
        </h1>
        <SearchBar
          locale={locale}
          townSlug={townSlug}
          initialQuery={sp.q ?? ""}
          placeholder={dict.hero.searchPlaceholder}
          buttonLabel={dict.hero.searchButton}
        />
      </header>

      <Suspense key={suspenseKey} fallback={<AISearchSkeleton query={sp.q} />}>
        <SearchResultsStream
          locale={locale}
          townSlug={townSlug}
          town={town}
          areas={areas}
          areaSlugById={areaSlugById}
          areaBySlug={areaBySlug}
          sp={sp}
        />
      </Suspense>
    </div>
  );
}
