import Link from "next/link";
import { Compass } from "lucide-react";

import { DEMO_TOWNS } from "@/features/discovery/demo-data";
import { getDictionary, type Locale, pickLocalized } from "@/lib/i18n";

interface SiteFooterProps {
  locale: Locale;
  townSlug: string;
}

export function SiteFooter({ locale, townSlug }: SiteFooterProps) {
  const dict = getDictionary(locale);
  const base = `/${locale}/${townSlug}`;

  return (
    <footer className="mt-16 border-t border-border bg-slate-50">
      <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 sm:grid-cols-2 sm:px-6 lg:grid-cols-4">
        <div className="space-y-2 sm:col-span-2 lg:col-span-1">
          <div className="flex items-center gap-2 font-bold text-foreground">
            <Compass className="h-5 w-5 text-primary" aria-hidden="true" />
            <span>{dict.brand}</span>
          </div>
          <p className="text-sm text-muted-foreground">{dict.footer.tagline}</p>
        </div>

        <div>
          <h3 className="text-xs font-semibold tracking-wider text-foreground uppercase">
            {dict.footer.explore}
          </h3>
          <ul className="mt-3 space-y-2 text-sm text-muted-foreground">
            <li>
              <Link href={base} className="hover:text-foreground">
                {dict.nav.home}
              </Link>
            </li>
            <li>
              <Link href={`${base}/categories`} className="hover:text-foreground">
                {dict.nav.categories}
              </Link>
            </li>
            <li>
              <Link href={`${base}/search`} className="hover:text-foreground">
                {dict.nav.search}
              </Link>
            </li>
            <li>
              <Link href={`${base}/offers`} className="hover:text-foreground">
                {dict.nav.offers}
              </Link>
            </li>
          </ul>
        </div>

        <div>
          <h3 className="text-xs font-semibold tracking-wider text-foreground uppercase">
            {dict.footer.towns}
          </h3>
          <ul className="mt-3 space-y-2 text-sm text-muted-foreground">
            {DEMO_TOWNS.map((town) => (
              <li key={town.slug}>
                <Link href={`/${locale}/${town.slug}`} className="hover:text-foreground">
                  {pickLocalized(town.nameEn, town.nameTe, locale)}
                </Link>
              </li>
            ))}
          </ul>
        </div>

        <div>
          <h3 className="text-xs font-semibold tracking-wider text-foreground uppercase">
            {dict.footer.language}
          </h3>
          <ul className="mt-3 space-y-2 text-sm text-muted-foreground">
            <li>
              <Link href={`/en/${townSlug}`} className="hover:text-foreground">
                English
              </Link>
            </li>
            <li>
              <Link href={`/te/${townSlug}`} className="hover:text-foreground">
                తెలుగు (Telugu)
              </Link>
            </li>
          </ul>
        </div>
      </div>

      <div className="border-t border-border px-4 py-4 text-center text-xs text-muted-foreground">
        {dict.footer.copyright}
      </div>
    </footer>
  );
}
