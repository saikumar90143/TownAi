import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { CategoryCard } from "@/features/discovery/components/CategoryCard";
import {
  fetchLiveCategoryTree,
  liveCategoryToDemoCategory,
  resolveTown,
} from "@/features/discovery/api";
import { DEMO_CATEGORIES, getCategoryCountsForTown } from "@/features/discovery/demo-data";
import { getDictionary, isLocale, pickLocalized } from "@/lib/i18n";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; townSlug: string }>;
}): Promise<Metadata> {
  const { locale, townSlug } = await params;
  if (!isLocale(locale) || !(await resolveTown(townSlug))) return {};
  const dict = getDictionary(locale);
  return {
    title: dict.nav.categories,
    alternates: {
      canonical: `/${locale}/${townSlug}/categories`,
      languages: {
        en: `/en/${townSlug}/categories`,
        te: `/te/${townSlug}/categories`,
      },
    },
  };
}

export default async function CategoriesPage({
  params,
}: {
  params: Promise<{ locale: string; townSlug: string }>;
}) {
  const { locale, townSlug } = await params;
  if (!isLocale(locale)) notFound();
  const town = await resolveTown(townSlug);
  if (!town) notFound();

  const dict = getDictionary(locale);
  const liveCats = town.isLive ? await fetchLiveCategoryTree(townSlug) : [];
  const categories =
    town.isLive && liveCats.length > 0
      ? liveCats.map(liveCategoryToDemoCategory)
      : DEMO_CATEGORIES;
  const counts =
    town.isLive && liveCats.length > 0
      ? Object.fromEntries(liveCats.map((c) => [c.slug, c.business_count]))
      : getCategoryCountsForTown(townSlug);

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{dict.nav.categories}</h1>
        <p className="text-sm text-muted-foreground">
          {pickLocalized(town.nameEn, town.nameTe, locale)}
        </p>
      </header>

      <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
        {categories.map((category) => (
          <CategoryCard
            key={category.slug}
            category={category}
            locale={locale}
            townSlug={townSlug}
            count={counts[category.slug] ?? 0}
            listingsLabel={dict.sections.listingsCount}
          />
        ))}
      </div>
    </div>
  );
}
