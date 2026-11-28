"use client";

import { use, useEffect, useState } from "react";

import { Card } from "@/components/ui/card";
import { merchantFetch } from "@/features/merchant/api";

interface BusinessFunnelSummary {
  business_id: string;
  days: number;
  search_impressions: number;
  sponsored_impressions: number;
  sponsored_clicks: number;
  profile_views: number;
  call_clicks: number;
  whatsapp_clicks: number;
  website_clicks: number;
  directions_clicks: number;
  share_clicks: number;
  offer_views: number;
  offer_clicks: number;
  total_events: number;
}

export default function EngagementPage({
  params,
}: {
  params: Promise<{ businessId: string }>;
}) {
  const { businessId } = use(params);
  const [summary, setSummary] = useState<BusinessFunnelSummary | null>(null);
  const [days, setDays] = useState<number>(30);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
    merchantFetch<BusinessFunnelSummary>(
      `/analytics/businesses/${businessId}/summary?days=${days}`,
    )
      .then(setSummary)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load analytics."));
  }, [businessId, days]);

  const cards = summary
    ? [
        { label: "Search Appearances", value: summary.search_impressions },
        { label: "Sponsored Impressions", value: summary.sponsored_impressions },
        { label: "Sponsored Clicks", value: summary.sponsored_clicks },
        { label: "Profile Views", value: summary.profile_views },
        { label: "Phone Clicks", value: summary.call_clicks },
        { label: "WhatsApp Clicks", value: summary.whatsapp_clicks },
        { label: "Website Visits", value: summary.website_clicks },
        { label: "Directions Clicks", value: summary.directions_clicks },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Business Performance &amp; Analytics</h1>
          <p className="text-sm text-slate-600">
            Track organic &amp; sponsored visibility and customer contact actions for your listing.
          </p>
        </div>
        <select
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="h-9 rounded-md border border-slate-300 bg-white px-3 text-sm"
        >
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
        </select>
      </div>

      {error && <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}

      {summary ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {cards.map((c) => (
            <Card key={c.label} className="p-5">
              <div className="text-xs font-medium text-slate-500">{c.label}</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">{c.value}</div>
            </Card>
          ))}
        </div>
      ) : (
        <Card className="p-6 text-sm text-slate-500">Loading engagement metrics...</Card>
      )}

      <p className="text-xs text-slate-500">
        Note: Phone, WhatsApp, and website clicks record resident contact actions initiated on
        TownPulse and do not represent confirmed offline enquiries or sales.
      </p>
    </div>
  );
}
