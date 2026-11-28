"use client";

import { useEffect } from "react";
import Link from "next/link";
import { BadgeCheck, ExternalLink, MapPin, MessageCircle, Phone } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import type { LiveSearchResultItem } from "@/features/discovery/api";
import { trackAnalyticsEvent, trackAnalyticsEvents } from "@/lib/analytics";
import { pickLocalized, type Locale } from "@/lib/i18n";

interface SponsoredResultsSectionProps {
  items: LiveSearchResultItem[];
  locale: Locale;
  townSlug: string;
}

export function SponsoredResultsSection({
  items,
  locale,
  townSlug,
}: SponsoredResultsSectionProps) {
  useEffect(() => {
    if (items.length === 0) return;
    trackAnalyticsEvents(
      items.map((item) => ({
        business_id: item.id,
        event_type: "sponsored_impression",
        locale,
        campaign_id: item.campaign_id,
        placement_id: item.placement_id,
        metadata: {
          position: item.placement_position ?? 0,
          town: townSlug,
        },
      })),
    );
  }, [items, locale, townSlug]);

  if (items.length === 0) return null;

  return (
    <section aria-label="Sponsored Results" className="space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-bold uppercase tracking-wider text-amber-900">
            Sponsored Results
          </h2>
          <Badge variant="sponsored">Promoted</Badge>
        </div>
        <span className="text-xs text-slate-500">
          {items.length} of 5 category placements active
        </span>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {items.map((biz) => {
          const name = pickLocalized(biz.name_en, biz.name_te ?? undefined, locale);
          const desc = pickLocalized(
            biz.short_description_en ?? "",
            biz.short_description_te ?? undefined,
            locale,
          );
          const landmark = pickLocalized(
            biz.landmark_en ?? "",
            biz.landmark_te ?? undefined,
            locale,
          );
          const href = `/${locale}/${townSlug}/b/${biz.slug}`;
          return (
            <Card
              key={biz.id}
              className="flex flex-col justify-between border-amber-200 bg-amber-50/30 p-4 shadow-xs"
            >
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <Badge variant="sponsored">{biz.sponsored_label ?? "Sponsored"}</Badge>
                    {biz.placement_position && (
                      <span className="text-[11px] font-semibold text-amber-800">
                        #{biz.placement_position}
                      </span>
                    )}
                  </div>
                  {biz.is_verified && (
                    <Badge variant="verified">
                      <BadgeCheck className="h-3 w-3" /> Verified
                    </Badge>
                  )}
                </div>

                <Link
                  href={href}
                  onClick={() =>
                    trackAnalyticsEvent({
                      business_id: biz.id,
                      event_type: "sponsored_click",
                      locale,
                      campaign_id: biz.campaign_id,
                      placement_id: biz.placement_id,
                    })
                  }
                  className="block text-base font-bold text-slate-900 hover:text-teal-700"
                >
                  {name}
                </Link>
                {desc && <p className="line-clamp-2 text-xs text-slate-600">{desc}</p>}
                {landmark && (
                  <p className="flex items-center gap-1 text-xs text-slate-500">
                    <MapPin className="h-3.5 w-3.5 shrink-0 text-teal-600" />
                    {landmark}
                  </p>
                )}
              </div>

              <div className="mt-4 flex flex-wrap gap-2 border-t border-amber-200/70 pt-3 text-xs">
                {biz.primary_phone && (
                  <a
                    href={`tel:${biz.primary_phone}`}
                    onClick={() =>
                      trackAnalyticsEvent({
                        business_id: biz.id,
                        event_type: "call_click",
                        locale,
                        campaign_id: biz.campaign_id,
                        placement_id: biz.placement_id,
                      })
                    }
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <Phone className="h-3.5 w-3.5 text-teal-600" /> Call
                  </a>
                )}
                {biz.whatsapp_phone && (
                  <a
                    href={`https://wa.me/${biz.whatsapp_phone.replace(/\D/g, "")}`}
                    target="_blank"
                    rel="noreferrer"
                    onClick={() =>
                      trackAnalyticsEvent({
                        business_id: biz.id,
                        event_type: "whatsapp_click",
                        locale,
                        campaign_id: biz.campaign_id,
                        placement_id: biz.placement_id,
                      })
                    }
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <MessageCircle className="h-3.5 w-3.5 text-emerald-600" /> WhatsApp
                  </a>
                )}
                {biz.website_url && (
                  <a
                    href={biz.website_url}
                    target="_blank"
                    rel="noreferrer"
                    onClick={() =>
                      trackAnalyticsEvent({
                        business_id: biz.id,
                        event_type: "website_click",
                        locale,
                        campaign_id: biz.campaign_id,
                        placement_id: biz.placement_id,
                      })
                    }
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <ExternalLink className="h-3.5 w-3.5 text-slate-600" /> Website
                  </a>
                )}
              </div>
            </Card>
          );
        })}
      </div>
    </section>
  );
}
