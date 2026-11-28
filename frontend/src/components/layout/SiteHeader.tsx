import { Suspense } from "react";
import Link from "next/link";
import { Compass } from "lucide-react";

import { LocaleToggle } from "@/components/layout/LocaleToggle";
import { MobileNav } from "@/components/layout/MobileNav";
import { TownSelector, type TownOption } from "@/components/layout/TownSelector";
import { DEMO_TOWNS } from "@/features/discovery/demo-data";
import { getDictionary, type Locale } from "@/lib/i18n";

interface SiteHeaderProps {
  locale: Locale;
  townSlug: string;
  towns?: readonly TownOption[];
  isLive?: boolean;
}

export function SiteHeader({ locale, townSlug, towns, isLive = false }: SiteHeaderProps) {
  const dict = getDictionary(locale);
  const base = `/${locale}/${townSlug}`;
  const townOptions = towns && towns.length > 0 ? towns : DEMO_TOWNS;
  const navItems = [
    { href: base, label: dict.nav.home },
    { href: `${base}/categories`, label: dict.nav.categories },
    { href: `${base}/search`, label: dict.nav.search },
    { href: `${base}/offers`, label: dict.nav.offers },
  ];

  return (
    <header className="sticky top-0 z-30 border-b border-border bg-background/95 backdrop-blur">
      {!isLive ? (
        <div className="bg-amber-50 px-4 py-1.5 text-center text-xs font-medium text-amber-900">
          {dict.demoBanner}
        </div>
      ) : null}
      <div className="relative mx-auto flex max-w-6xl items-center justify-between gap-2 px-3 py-3 sm:gap-3 sm:px-6">
        <div className="flex min-w-0 items-center gap-2 sm:gap-3">
          <Link
            href={base}
            aria-label={dict.brand}
            className="flex shrink-0 items-center gap-2 text-base font-bold tracking-tight text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:text-lg"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <Compass className="h-4 w-4" aria-hidden="true" />
            </span>
            <span className="hidden min-[420px]:inline">{dict.brand}</span>
          </Link>

          <TownSelector
            locale={locale}
            currentTownSlug={townSlug}
            towns={townOptions}
            label={dict.nav.townLabel}
          />
        </div>

        <nav aria-label="Primary navigation" className="hidden items-center gap-1 md:flex">
          {navItems.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="rounded-lg px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          <Suspense
            fallback={
              <span className="inline-flex min-h-10 items-center rounded-lg border border-border px-3 text-xs font-semibold">
                {locale === "en" ? "తెలుగు" : "EN"}
              </span>
            }
          >
            <LocaleToggle locale={locale} townSlug={townSlug} />
          </Suspense>
          <MobileNav
            items={navItems}
            openLabel={dict.nav.menuOpen}
            closeLabel={dict.nav.menuClose}
          />
        </div>
      </div>
    </header>
  );
}
