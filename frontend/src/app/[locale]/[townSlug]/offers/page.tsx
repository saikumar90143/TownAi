import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { buttonVariants } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { OfferCard } from "@/features/discovery/components/OfferCard";
import {
  fetchLiveCategoryTree,
  liveCategoryToDemoCategory,
  resolveTown,
} from "@/features/discovery/api";
import { DEMO_CATEGORIES, getOffersForTown } from "@/features/discovery/demo-data";
import { getDictionary, isLocale, pickLocalized } from "@/lib/i18n";

export async function generateMetadata({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; townSlug: string }>;
  searchParams: Promise<{ category?: string }>;
}): Promise<Metadata> {
  const { locale, townSlug } = await params;
  const sp = await searchParams;
  if (!isLocale(locale)) return {};
  const town = await resolveTown(townSlug);
  if (!town) return {};
  const dict = getDictionary(locale);
  const townName = pickLocalized(town.nameEn, town.nameTe, locale);
  const description = `Active local offers and deals from verified businesses in ${townName}.`;
  return {
    title: `${dict.nav.offers} — ${townName}`,
    description,
    alternates: {
      canonical: `/${locale}/${townSlug}/offers`,
      languages: {
        en: `/en/${townSlug}/offers`,
        te: `/te/${townSlug}/offers`,
      },
    },
    openGraph: {
      title: `${dict.nav.offers} — ${townName}`,
      description,
      url: `/${locale}/${townSlug}/offers`,
      type: "website",
      locale: locale === "te" ? "te_IN" : "en_IN",
    },
    ...(sp.category ? { robots: { index: false, follow: true } } : {}),
  };
}

export default async function OffersPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; townSlug: string }>;
  searchParams: Promise<{ category?: string }>;
}) {
  const { locale, townSlug } = await params;
  const sp = await searchParams;
  if (!isLocale(locale)) notFound();
  const town = await resolveTown(townSlug);
  if (!town) notFound();

  const dict = getDictionary(locale);
  const liveCats = town.isLive ? await fetchLiveCategoryTree(townSlug) : [];
  const categories =
    town.isLive && liveCats.length > 0
      ? liveCats.map(liveCategoryToDemoCategory)
      : DEMO_CATEGORIES;
  const offers = town.isLive ? [] : getOffersForTown(townSlug, sp.category);
  const offersPath = `/${locale}/${townSlug}/offers`;

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
          {dict.sections.localOffers}
        </h1>
        <p className="text-sm text-muted-foreground">
          {pickLocalized(town.nameEn, town.nameTe, locale)}
        </p>
      </header>

      <div className="flex flex-wrap gap-2">
        <Link
          href={offersPath}
          className={buttonVariants({
            variant: !sp.category ? "default" : "outline",
            size: "sm",
          })}
        >
          {dict.sections.viewAllOffers}
        </Link>
        {categories.map((cat) => (
          <Link
            key={cat.slug}
            href={`${offersPath}?category=${cat.slug}`}
            className={buttonVariants({
              variant: sp.category === cat.slug ? "default" : "outline",
              size: "sm",
            })}
          >
            {pickLocalized(cat.nameEn, cat.nameTe, locale)}
          </Link>
        ))}
      </div>

      {offers.length > 0 ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {offers.map((offer) => (
            <OfferCard key={offer.id} offer={offer} locale={locale} />
          ))}
        </div>
      ) : (
        <EmptyState
          title={dict.states.emptyTitle}
          description={dict.states.emptyDesc}
          actionHref={offersPath}
          actionLabel={dict.filters.reset}
        />
      )}
    </div>
  );
}
