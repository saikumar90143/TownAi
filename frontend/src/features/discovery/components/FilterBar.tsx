"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { Button } from "@/components/ui/button";
import type { DemoArea } from "@/features/discovery/demo-data";
import { getDictionary, type Locale, pickLocalized } from "@/lib/i18n";

interface FilterBarProps {
  locale: Locale;
  areas: readonly DemoArea[];
  totalResults: number;
}

export function FilterBar({ locale, areas, totalResults }: FilterBarProps) {
  const dict = getDictionary(locale);
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const currentArea = searchParams.get("area") ?? "";
  const verifiedOnly = searchParams.get("verified") === "true";
  const openNow = searchParams.get("openNow") === "true";
  const sort = searchParams.get("sort") ?? "recommended";

  function updateParam(key: string, value: string | null) {
    const next = new URLSearchParams(searchParams.toString());
    if (!value) {
      next.delete(key);
    } else {
      next.set(key, value);
    }
    const qs = next.toString();
    router.push(qs ? `${pathname}?${qs}` : pathname);
  }

  function resetFilters() {
    const next = new URLSearchParams();
    const q = searchParams.get("q");
    if (q) next.set("q", q);
    const qs = next.toString();
    router.push(qs ? `${pathname}?${qs}` : pathname);
  }

  const hasActiveFilters = Boolean(
    currentArea || verifiedOnly || openNow || sort !== "recommended"
  );

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-border bg-slate-50/80 p-3.5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label={dict.filters.allAreas}
          value={currentArea}
          onChange={(e) => updateParam("area", e.target.value || null)}
          className="min-h-10 rounded-lg border border-border bg-background px-3 text-xs font-medium text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:text-sm"
        >
          <option value="">{dict.filters.allAreas}</option>
          {areas.map((area) => (
            <option key={area.slug} value={area.slug}>
              {pickLocalized(area.nameEn, area.nameTe, locale)}
            </option>
          ))}
        </select>

        <Button
          type="button"
          size="sm"
          variant={verifiedOnly ? "default" : "outline"}
          aria-pressed={verifiedOnly}
          onClick={() => updateParam("verified", verifiedOnly ? null : "true")}
        >
          {dict.filters.verifiedOnly}
        </Button>

        <Button
          type="button"
          size="sm"
          variant={openNow ? "default" : "outline"}
          aria-pressed={openNow}
          onClick={() => updateParam("openNow", openNow ? null : "true")}
        >
          {dict.filters.openNow}
        </Button>

        {hasActiveFilters ? (
          <Button type="button" size="sm" variant="ghost" onClick={resetFilters}>
            {dict.filters.reset}
          </Button>
        ) : null}
      </div>

      <div className="flex items-center justify-between gap-3 sm:justify-end">
        <span className="text-xs font-medium text-muted-foreground">
          {totalResults} {dict.filters.resultsFound}
        </span>
        <select
          aria-label={dict.filters.sortBy}
          value={sort}
          onChange={(e) =>
            updateParam("sort", e.target.value === "recommended" ? null : e.target.value)
          }
          className="min-h-10 rounded-lg border border-border bg-background px-3 text-xs font-medium text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:text-sm"
        >
          <option value="recommended">{dict.filters.sortRelevance}</option>
          <option value="newest">{dict.filters.sortNewest}</option>
        </select>
      </div>
    </div>
  );
}
