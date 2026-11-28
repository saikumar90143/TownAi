import Link from "next/link";
import { GraduationCap, HeartPulse, Pill, ShoppingBag, Utensils, Wrench } from "lucide-react";

import { Card } from "@/components/ui/card";
import type { DemoCategory } from "@/features/discovery/demo-data";
import { type Locale, pickLocalized } from "@/lib/i18n";

const ICON_MAP = {
  "heart-pulse": HeartPulse,
  pill: Pill,
  utensils: Utensils,
  wrench: Wrench,
  "shopping-bag": ShoppingBag,
  "graduation-cap": GraduationCap,
} as const;

interface CategoryCardProps {
  category: DemoCategory;
  locale: Locale;
  townSlug: string;
  count: number;
  listingsLabel: string;
}

export function CategoryCard({
  category,
  locale,
  townSlug,
  count,
  listingsLabel,
}: CategoryCardProps) {
  const Icon = ICON_MAP[category.icon];
  return (
    <Link
      href={`/${locale}/${townSlug}/categories/${category.slug}`}
      className="group block focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-xl"
    >
      <Card className="flex h-full items-center gap-3.5 p-4 transition-all group-hover:border-primary/40 group-hover:shadow-sm">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-teal-50 text-primary transition-colors group-hover:bg-primary group-hover:text-primary-foreground">
          <Icon className="h-5 w-5" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <h3 className="truncate text-sm font-semibold text-foreground">
            {pickLocalized(category.nameEn, category.nameTe, locale)}
          </h3>
          <p className="text-xs text-muted-foreground">
            {count} {listingsLabel}
          </p>
        </div>
      </Card>
    </Link>
  );
}
