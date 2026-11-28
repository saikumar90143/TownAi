"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

import type { Locale } from "@/lib/i18n";

interface LocaleToggleProps {
  locale: Locale;
  townSlug: string;
}

export function LocaleToggle({ locale, townSlug }: LocaleToggleProps) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const targetLocale: Locale = locale === "en" ? "te" : "en";

  const swappedPath = pathname.startsWith(`/${locale}`)
    ? pathname.replace(`/${locale}`, `/${targetLocale}`)
    : `/${targetLocale}/${townSlug}`;
  const query = searchParams.toString();
  const href = query ? `${swappedPath}?${query}` : swappedPath;

  return (
    <Link
      href={href}
      hrefLang={targetLocale}
      aria-label={targetLocale === "te" ? "Switch to Telugu" : "Switch to English"}
      className="inline-flex min-h-10 items-center rounded-lg border border-border bg-background px-3 text-xs font-semibold text-foreground transition-colors hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {targetLocale === "te" ? "తెలుగు" : "EN"}
    </Link>
  );
}
