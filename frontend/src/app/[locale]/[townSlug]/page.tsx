import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowRight, Building2, MapPin } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { BusinessCard } from "@/features/discovery/components/BusinessCard";
import { CategoryCard } from "@/features/discovery/components/CategoryCard";
import { OfferCard } from "@/features/discovery/components/OfferCard";
import { SearchBar } from "@/features/discovery/components/SearchBar";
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
  DEMO_CATEGORIES,
  getAreasForTown,
  getCategoryCountsForTown,
  getOffersForTown,
  searchTownBusinesses,
} from "@/features/discovery/demo-data";
import { getDictionary, isLocale, pickLocalized } from "@/lib/i18n";
import { absoluteUrl, safeJsonLd } from "@/lib/seo";

export default async function TownHomePage({
  params,
}: {
  params: Promise<{ locale: string; townSlug: string }>;
}) {
  const { locale, townSlug } = await params;
  if (!isLocale(locale)) notFound();
  const town = await resolveTown(townSlug);
  if (!town) notFound();

  const dict = getDictionary(locale);
  const townName = pickLocalized(town.nameEn, town.nameTe, locale);
  const liveAreas = town.isLive && town.id ? await fetchLiveTownAreas(town.id) : [];
  const areas =
    town.isLive && liveAreas.length > 0
      ? liveAreas.map((a) => liveAreaToDemoArea(a, townSlug))
      : getAreasForTown(townSlug);
  const areaSlugById = Object.fromEntries(liveAreas.map((a) => [a.id, a.slug]));
  const areaBySlug = Object.fromEntries(
    areas.map((a) => [a.slug, pickLocalized(a.nameEn, a.nameTe, locale)])
  );

  const liveCats = town.isLive ? await fetchLiveCategoryTree(townSlug) : [];
  const liveSearch = town.isLive
    ? await searchTownLive(townSlug, { sort: "newest", pageSize: 12 })
    : null;

  const categoriesToShow =
    town.isLive && liveCats.length > 0
      ? liveCats.map(liveCategoryToDemoCategory)
      : DEMO_CATEGORIES;

  const categoryCounts =
    town.isLive && liveCats.length > 0
      ? Object.fromEntries(liveCats.map((c) => [c.slug, c.business_count]))
      : getCategoryCountsForTown(townSlug);

  const liveCardBusinesses =
    town.isLive && liveSearch
      ? [...liveSearch.sponsored_results, ...liveSearch.organic_results].map((item) =>
          liveResultToCardBusiness(item, townSlug, areaSlugById),
        )
      : null;

  const allTownBusinesses = liveCardBusinesses ?? searchTownBusinesses(townSlug, {});
  const popularBusinesses = (
    liveCardBusinesses
      ? liveCardBusinesses
      : allTownBusinesses.filter((b) => b.isPopular)
  ).slice(0, 6);
  const recentBusinesses = (
    liveCardBusinesses ?? searchTownBusinesses(townSlug, { sort: "newest" })
  ).slice(0, 6);
  const offers = town.isLive ? [] : getOffersForTown(townSlug).slice(0, 3);
  const base = `/${locale}/${townSlug}`;
  const quickQueries =
    locale === "te" ? ["క్లినిక్", "మెడికల్", "టిఫిన్"] : ["Clinic", "Pharmacy", "Tiffin", "AC Repair"];

  const webSiteJsonLd = {
    "@context": "https://schema.org",
    "@type": "WebSite",
    name: `${townName} — TownPulse`,
    url: absoluteUrl(base),
    potentialAction: {
      "@type": "SearchAction",
      target: `${absoluteUrl(`${base}/search`)}?q={search_term_string}`,
      "query-input": "required name=search_term_string",
    },
  };

  return (
    <div className="space-y-12">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: safeJsonLd(webSiteJsonLd) }}
      />
      {/* 1. Hero Search */}
      <section className="rounded-2xl border border-teal-100 bg-gradient-to-br from-teal-50/80 via-white to-slate-50 px-5 py-8 shadow-xs sm:px-8 sm:py-12">
        <div className="mx-auto max-w-3xl space-y-5 text-center">
          <Badge variant="verified" className="mx-auto">
            {dict.hero.eyebrow}
          </Badge>
          <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-4xl">
            {dict.hero.titlePrefix} <span className="text-primary">{townName}</span>
          </h1>
          <p className="mx-auto max-w-2xl text-sm text-muted-foreground sm:text-base">
            {dict.hero.subtitle}
          </p>
          <div className="pt-1">
            <SearchBar
              locale={locale}
              townSlug={townSlug}
              placeholder={dict.hero.searchPlaceholder}
              buttonLabel={dict.hero.searchButton}
            />
          </div>
          <div className="flex flex-wrap items-center justify-center gap-2 text-xs text-muted-foreground">
            <span>{dict.hero.popularSearches}</span>
            {quickQueries.map((term) => (
              <Link
                key={term}
                href={`${base}/search?q=${encodeURIComponent(term)}`}
                className="rounded-full border border-border bg-background px-3 py-1 font-medium text-foreground transition-colors hover:border-primary/40 hover:text-primary"
              >
                {term}
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* 2. Popular Categories */}
      <section aria-labelledby="heading-categories" className="space-y-4">
        <div className="flex items-center justify-between gap-2">
          <h2 id="heading-categories" className="text-lg font-bold tracking-tight sm:text-xl">
            {dict.sections.popularCategories}
          </h2>
          <Link
            href={`${base}/categories`}
            className="inline-flex items-center gap-1 text-sm font-semibold text-primary hover:underline"
          >
            {dict.sections.viewAllCategories}
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {categoriesToShow.map((category) => (
            <CategoryCard
              key={category.slug}
              category={category}
              locale={locale}
              townSlug={townSlug}
              count={categoryCounts[category.slug] ?? 0}
              listingsLabel={dict.sections.listingsCount}
            />
          ))}
        </div>
      </section>

      {/* 3. Popular Businesses */}
      <section aria-labelledby="heading-popular" className="space-y-4">
        <h2 id="heading-popular" className="text-lg font-bold tracking-tight sm:text-xl">
          {dict.sections.popularBusinesses}
        </h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {popularBusinesses.map((biz) => (
            <BusinessCard
              key={biz.slug}
              business={biz}
              locale={locale}
              areaName={areaBySlug[biz.areaSlug]}
            />
          ))}
        </div>
      </section>

      {/* 4. Discover by Area */}
      <section aria-labelledby="heading-areas" className="space-y-4">
        <h2 id="heading-areas" className="text-lg font-bold tracking-tight sm:text-xl">
          {dict.sections.discoverByArea}
        </h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {areas.map((area) => (
            <Link
              key={area.slug}
              href={`${base}/search?area=${area.slug}`}
              className="group block rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <Card className="flex items-center justify-between p-4 transition-colors group-hover:border-primary/40">
                <div className="flex items-center gap-3">
                  <MapPin className="h-4 w-4 text-primary" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-semibold text-foreground">
                      {pickLocalized(area.nameEn, area.nameTe, locale)}
                    </p>
                    {area.pincode ? (
                      <p className="text-xs text-muted-foreground">PIN {area.pincode}</p>
                    ) : null}
                  </div>
                </div>
                <ArrowRight
                  className="h-4 w-4 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-primary"
                  aria-hidden="true"
                />
              </Card>
            </Link>
          ))}
        </div>
      </section>

      {/* 5. Local Offers */}
      {offers.length > 0 ? (
        <section aria-labelledby="heading-offers" className="space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 id="heading-offers" className="text-lg font-bold tracking-tight sm:text-xl">
              {dict.sections.localOffers}
            </h2>
            <Link
              href={`${base}/offers`}
              className="inline-flex items-center gap-1 text-sm font-semibold text-primary hover:underline"
            >
              {dict.sections.viewAllOffers}
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {offers.map((offer) => (
              <OfferCard key={offer.id} offer={offer} locale={locale} />
            ))}
          </div>
        </section>
      ) : null}

      {/* 6. Recently Added Businesses */}
      <section aria-labelledby="heading-recent" className="space-y-4">
        <h2 id="heading-recent" className="text-lg font-bold tracking-tight sm:text-xl">
          {dict.sections.recentlyAdded}
        </h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {recentBusinesses.map((biz) => (
            <BusinessCard
              key={biz.slug}
              business={biz}
              locale={locale}
              areaName={areaBySlug[biz.areaSlug]}
            />
          ))}
        </div>
      </section>

      {/* 7. Business Registration CTA (Informational only — onboarding comes in Phase 5+) */}
      <section aria-labelledby="heading-cta">
        <Card className="flex flex-col items-start justify-between gap-5 border-teal-200 bg-teal-50/50 p-6 sm:flex-row sm:items-center sm:p-8">
          <div className="flex items-start gap-4">
            <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground">
              <Building2 className="h-6 w-6" aria-hidden="true" />
            </span>
            <div className="space-y-1">
              <h2 id="heading-cta" className="text-lg font-bold text-foreground">
                {dict.sections.ctaTitle}
              </h2>
              <p className="max-w-xl text-sm text-muted-foreground">{dict.sections.ctaSubtitle}</p>
            </div>
          </div>
          <Link
            href="/merchant/onboarding"
            className={buttonVariants({ className: "w-full shrink-0 sm:w-auto" })}
          >
            {dict.sections.ctaTitle} →
          </Link>
        </Card>
      </section>
    </div>
  );
}
