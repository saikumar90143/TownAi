import { Suspense } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { EmptyState } from "@/components/ui/empty-state";
import { Pagination } from "@/components/ui/pagination";
import { BusinessCard } from "@/features/discovery/components/BusinessCard";
import { FilterBar } from "@/features/discovery/components/FilterBar";
import { SponsoredResultsSection } from "@/features/discovery/components/SponsoredResultsSection";
import {
  fetchLiveCategoryTree,
  fetchLiveTownAreas,
  liveAreaToDemoArea,
  liveCategoryToDemoCategory,
  liveResultToCardBusiness,
  resolveTown,
  searchTownLive,
} from "@/features/discovery/api";
import {
  getAreasForTown,
  getCategoryBySlug,
  searchTownBusinesses,
} from "@/features/discovery/demo-data";
import { getDictionary, isLocale, pickLocalized } from "@/lib/i18n";
import { buildBreadcrumbJsonLd, safeJsonLd } from "@/lib/seo";

const PAGE_SIZE = 12;

export async function generateMetadata({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; townSlug: string; categorySlug: string }>;
  searchParams: Promise<{
    area?: string;
    verified?: string;
    openNow?: string;
    sort?: string;
    page?: string;
  }>;
}): Promise<Metadata> {
  const { locale, townSlug, categorySlug } = await params;
  const sp = await searchParams;
  if (!isLocale(locale)) return {};
  const town = await resolveTown(townSlug);
  const liveCats = town?.isLive ? await fetchLiveCategoryTree(townSlug) : [];
  const liveCat = liveCats.find((c) => c.slug === categorySlug);
  const category = liveCat ? liveCategoryToDemoCategory(liveCat) : getCategoryBySlug(categorySlug);
  if (!town || !category) return {};

  const catName = pickLocalized(category.nameEn, category.nameTe, locale);
  const townName = pickLocalized(town.nameEn, town.nameTe, locale);
  const description = `Explore ${catName} in ${townName}. Compare verified local businesses, opening hours, and directions.`;
  const hasFilterParams = Boolean(
    sp.area || sp.verified || sp.openNow || (sp.sort && sp.sort !== "recommended")
  );
  return {
    title: `${catName} in ${townName}`,
    description,
    alternates: {
      canonical: `/${locale}/${townSlug}/categories/${categorySlug}`,
      languages: {
        en: `/en/${townSlug}/categories/${categorySlug}`,
        te: `/te/${townSlug}/categories/${categorySlug}`,
      },
    },
    openGraph: {
      title: `${catName} in ${townName}`,
      description,
      url: `/${locale}/${townSlug}/categories/${categorySlug}`,
      type: "website",
      locale: locale === "te" ? "te_IN" : "en_IN",
    },
    ...(hasFilterParams ? { robots: { index: false, follow: true } } : {}),
  };
}

export default async function CategoryListingPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; townSlug: string; categorySlug: string }>;
  searchParams: Promise<{
    area?: string;
    verified?: string;
    openNow?: string;
    sort?: string;
    page?: string;
  }>;
}) {
  const { locale, townSlug, categorySlug } = await params;
  const sp = await searchParams;
  if (!isLocale(locale)) notFound();
  const town = await resolveTown(townSlug);
  const liveCats = town?.isLive ? await fetchLiveCategoryTree(townSlug) : [];
  const liveCat = liveCats.find((c) => c.slug === categorySlug);
  const category = liveCat ? liveCategoryToDemoCategory(liveCat) : getCategoryBySlug(categorySlug);
  if (!town || !category) notFound();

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

  const requestedPage = Math.max(1, Number.parseInt(sp.page ?? "1", 10) || 1);
  const live = town.isLive
    ? await searchTownLive(townSlug, {
        category: categorySlug,
        area: sp.area,
        verified: sp.verified === "true",
        openNow: sp.openNow === "true",
        sort: sp.sort === "newest" ? "newest" : "relevance",
        page: requestedPage,
        pageSize: PAGE_SIZE,
      })
    : null;
  const sponsoredResults = live?.sponsored_results ?? [];

  const allDemoBusinesses = town.isLive
    ? []
    : searchTownBusinesses(townSlug, {
        category: categorySlug,
        area: sp.area,
        verified: sp.verified === "true",
        openNow: sp.openNow === "true",
        sort: sp.sort === "newest" ? "newest" : "recommended",
      });
  const totalCount = live ? live.pagination.total_items : allDemoBusinesses.length;
  const totalPages = live
    ? Math.max(1, live.pagination.total_pages)
    : Math.max(1, Math.ceil(allDemoBusinesses.length / PAGE_SIZE));
  const currentPage = Math.min(totalPages, requestedPage);
  const businesses = live
    ? live.organic_results.map((item) => liveResultToCardBusiness(item, townSlug, areaSlugById))
    : allDemoBusinesses.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);

  const base = `/${locale}/${townSlug}`;
  const catName = pickLocalized(category.nameEn, category.nameTe, locale);
  const breadcrumbJsonLd = buildBreadcrumbJsonLd([
    { name: dict.nav.home, path: base },
    { name: dict.nav.categories, path: `${base}/categories` },
    { name: catName, path: `${base}/categories/${categorySlug}` },
  ]);

  return (
    <div className="space-y-6">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: safeJsonLd(breadcrumbJsonLd) }}
      />
      <nav aria-label="Breadcrumb" className="text-xs text-muted-foreground">
        <Link href={base} className="hover:text-foreground">
          {dict.nav.home}
        </Link>{" "}
        /{" "}
        <Link href={`${base}/categories`} className="hover:text-foreground">
          {dict.nav.categories}
        </Link>{" "}
        / <span className="text-foreground">{catName}</span>
      </nav>

      <header className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{catName}</h1>
        <p className="text-sm text-muted-foreground">
          {pickLocalized(town.nameEn, town.nameTe, locale)}
        </p>
      </header>

      <Suspense fallback={null}>
        <FilterBar locale={locale} areas={areas} totalResults={totalCount} />
      </Suspense>

      <SponsoredResultsSection items={sponsoredResults} locale={locale} townSlug={townSlug} />

      {businesses.length > 0 ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {businesses.map((biz) => (
              <BusinessCard
                key={biz.slug}
                business={biz}
                locale={locale}
                areaName={areaBySlug[biz.areaSlug]}
              />
            ))}
          </div>
          <Pagination
            basePath={`${base}/categories/${categorySlug}`}
            currentPage={currentPage}
            totalPages={totalPages}
            queryParams={sp}
          />
        </>
      ) : (
        <EmptyState
          title={dict.states.emptyTitle}
          description={dict.states.emptyDesc}
          actionHref={`${base}/categories/${categorySlug}`}
          actionLabel={dict.filters.reset}
        />
      )}
    </div>
  );
}
