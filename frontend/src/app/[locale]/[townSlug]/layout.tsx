import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";

import { SiteFooter } from "@/components/layout/SiteFooter";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { fetchLiveTowns, resolveTown } from "@/features/discovery/api";
import { isLocale, pickLocalized } from "@/lib/i18n";

interface TownLayoutProps {
  children: React.ReactNode;
  params: Promise<{ locale: string; townSlug: string }>;
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; townSlug: string }>;
}): Promise<Metadata> {
  const { locale, townSlug } = await params;
  if (!isLocale(locale)) return {};
  const town = await resolveTown(townSlug);
  if (!town) return {};

  const townName = pickLocalized(town.nameEn, town.nameTe, locale);
  const title = `${townName} — TownPulse Local Discovery`;
  const description = `Discover verified businesses, shops, hospitals, restaurants, and services in ${townName}.`;
  return {
    title: {
      default: title,
      template: `%s | ${townName} — TownPulse`,
    },
    description,
    alternates: {
      canonical: `/${locale}/${townSlug}`,
      languages: {
        en: `/en/${townSlug}`,
        te: `/te/${townSlug}`,
      },
    },
    openGraph: {
      title,
      description,
      url: `/${locale}/${townSlug}`,
      type: "website",
      locale: locale === "te" ? "te_IN" : "en_IN",
    },
  };
}

export default async function TownLayout({ children, params }: TownLayoutProps) {
  const { locale, townSlug } = await params;
  const [town, liveTowns] = isLocale(locale)
    ? await Promise.all([resolveTown(townSlug), fetchLiveTowns()])
    : [null, []];
  if (!isLocale(locale) || !town) {
    notFound();
  }

  // If the user visits an old demo placeholder URL (e.g. /en/sample-town-alpha)
  // while live towns exist in the database, redirect them to the active live town.
  const primaryLiveTown = liveTowns[0];
  if (!town.isLive && primaryLiveTown) {
    redirect(`/${locale}/${primaryLiveTown.slug}`);
  }

  const townOptions =
    town.isLive && liveTowns.length > 0
      ? liveTowns.map((t) => ({
          slug: t.slug,
          nameEn: t.name_en,
          nameTe: t.name_te ?? t.name_en,
        }))
      : undefined;

  return (
    <div className="flex min-h-dvh flex-col bg-background text-foreground">
      <SiteHeader locale={locale} townSlug={townSlug} towns={townOptions} isLive={town.isLive} />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8">{children}</main>
      <SiteFooter locale={locale} townSlug={townSlug} />
    </div>
  );
}
