import Link from "next/link";
import { BadgeCheck, Clock, MapPin, Phone } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { type DemoBusiness, getCategoryBySlug } from "@/features/discovery/demo-data";
import { getDictionary, type Locale, pickLocalized } from "@/lib/i18n";

interface BusinessCardProps {
  business: DemoBusiness;
  locale: Locale;
  areaName?: string;
}

function getBusinessInitials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length >= 2) {
    return `${words[0]?.[0] ?? ""}${words[1]?.[0] ?? ""}`.toUpperCase();
  }
  return (words[0] ?? "TP").slice(0, 2).toUpperCase();
}

export function BusinessCard({ business, locale, areaName }: BusinessCardProps) {
  const dict = getDictionary(locale);
  const category = getCategoryBySlug(business.categorySlug);
  const profileHref = `/${locale}/${business.townSlug}/b/${business.slug}`;
  const displayName = pickLocalized(business.nameEn, business.nameTe, locale);
  const initials = getBusinessInitials(business.nameEn || displayName);

  return (
    <Card className="flex h-full flex-col justify-between p-4 transition-shadow hover:shadow-md">
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center gap-1.5">
          {business.isVerified ? (
            <Badge variant="verified">
              <BadgeCheck className="h-3.5 w-3.5" aria-hidden="true" />
              {dict.business.verified}
            </Badge>
          ) : null}
          <Badge variant={business.isOpenNow ? "open" : "closed"}>
            <Clock className="h-3 w-3" aria-hidden="true" />
            {business.isOpenNow ? dict.business.openNow : dict.business.closed}
          </Badge>
          {!business.isLive ? <Badge variant="demo">{dict.business.demo}</Badge> : null}
        </div>

        <div className="flex items-start gap-3">
          {business.logoUrl ? (
            <img
              src={business.logoUrl}
              alt={`${displayName} logo`}
              className="h-12 w-12 shrink-0 rounded-lg border border-border bg-white object-cover"
            />
          ) : (
            <span
              aria-hidden="true"
              className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg border border-primary/20 bg-primary/10 text-sm font-bold tracking-wide text-primary"
            >
              {initials}
            </span>
          )}
          <div className="min-w-0">
            <Link
              href={profileHref}
              className="text-base font-semibold text-foreground hover:text-primary focus-visible:outline-none focus-visible:underline"
            >
              {displayName}
            </Link>
            {category ? (
              <p className="mt-0.5 text-xs font-medium text-primary">
                {pickLocalized(category.nameEn, category.nameTe, locale)}
              </p>
            ) : null}
          </div>
        </div>

        <p className="line-clamp-2 text-sm text-muted-foreground">
          {pickLocalized(business.shortDescriptionEn, business.shortDescriptionTe, locale)}
        </p>

        <div className="flex items-start gap-1.5 text-xs text-muted-foreground">
          <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
          <span>
            {pickLocalized(business.landmarkEn, business.landmarkTe, locale)}
            {areaName ? ` · ${areaName}` : ""}
          </span>
        </div>
      </div>

      <div className="mt-4 flex items-center gap-2 border-t border-border pt-3">
        <a
          href={`tel:${business.phone}`}
          className={buttonVariants({ variant: "outline", size: "sm", className: "flex-1" })}
        >
          <Phone className="h-3.5 w-3.5" aria-hidden="true" />
          {dict.business.call}
        </a>
        <Link
          href={profileHref}
          className={buttonVariants({ variant: "default", size: "sm", className: "flex-1" })}
        >
          {dict.business.viewProfile}
        </Link>
      </div>
    </Card>
  );
}
