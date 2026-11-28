"use client";

import { useRouter } from "next/navigation";
import { MapPin } from "lucide-react";

import { type Locale, pickLocalized } from "@/lib/i18n";

export interface TownOption {
  slug: string;
  nameEn: string;
  nameTe: string;
}

interface TownSelectorProps {
  locale: Locale;
  currentTownSlug: string;
  towns: readonly TownOption[];
  label: string;
}

export function TownSelector({ locale, currentTownSlug, towns, label }: TownSelectorProps) {
  const router = useRouter();

  return (
    <div className="relative inline-flex items-center">
      <MapPin
        className="pointer-events-none absolute left-2.5 h-4 w-4 text-primary"
        aria-hidden="true"
      />
      <select
        aria-label={label}
        value={currentTownSlug}
        onChange={(e) => router.push(`/${locale}/${e.target.value}`)}
        className="h-10 max-w-[140px] cursor-pointer appearance-none truncate rounded-lg border border-border bg-secondary/70 py-1.5 pr-6 pl-8 text-xs font-medium text-foreground transition-colors hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:max-w-[210px] sm:text-sm"
      >
        {towns.map((town) => (
          <option key={town.slug} value={town.slug}>
            {pickLocalized(town.nameEn, town.nameTe, locale)}
          </option>
        ))}
      </select>
    </div>
  );
}
