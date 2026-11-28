import Link from "next/link";
import { Calendar, Tag } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { type DemoOffer, getBusinessBySlug } from "@/features/discovery/demo-data";
import { getDictionary, type Locale, pickLocalized } from "@/lib/i18n";

interface OfferCardProps {
  offer: DemoOffer;
  locale: Locale;
}

export function OfferCard({ offer, locale }: OfferCardProps) {
  const dict = getDictionary(locale);
  const business = getBusinessBySlug(offer.townSlug, offer.businessSlug);

  return (
    <Card className="flex h-full flex-col justify-between p-4">
      <div className="space-y-2">
        <div className="flex items-center justify-between gap-2">
          <Badge variant="verified">
            <Tag className="h-3 w-3" aria-hidden="true" />
            {dict.nav.offers}
          </Badge>
          <Badge variant="demo">{dict.business.demo}</Badge>
        </div>
        <h3 className="text-base font-semibold text-foreground">
          {pickLocalized(offer.titleEn, offer.titleTe, locale)}
        </h3>
        <p className="text-sm text-muted-foreground">
          {pickLocalized(offer.descriptionEn, offer.descriptionTe, locale)}
        </p>
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3 text-xs">
        <span className="inline-flex items-center gap-1 text-muted-foreground">
          <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
          {offer.validUntil}
        </span>
        {business ? (
          <Link
            href={`/${locale}/${offer.townSlug}/b/${business.slug}`}
            className="font-semibold text-primary hover:underline"
          >
            {pickLocalized(business.nameEn, business.nameTe, locale)} →
          </Link>
        ) : null}
      </div>
    </Card>
  );
}
