"use client";

import { useEffect, useState } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { merchantFetch } from "@/features/merchant/api";

interface AdminAnalyticsData {
  analytics_by_event?: Record<string, number>;
  recent_admin_actions?: Array<{
    id: string;
    action: string;
    entity_type: string;
    created_at: string;
  }>;
}

export function AdminAnalyticsDashboard() {
  const [data, setData] = useState<AdminAnalyticsData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    merchantFetch<AdminAnalyticsData>("/admin/analytics")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load analytics."));
  }, []);

  if (error) {
    return <Card className="p-6 text-sm text-red-600">{error}</Card>;
  }
  if (!data) {
    return <Card className="p-6 text-sm text-slate-500">Loading platform analytics...</Card>;
  }

  const events = data.analytics_by_event ?? {};
  const searchImpr = events.search_impression ?? 0;
  const sponsoredImpr = events.sponsored_impression ?? 0;
  const sponsoredClicks = events.sponsored_click ?? 0;
  const profileViews = events.profile_view ?? 0;
  const contactClicks =
    (events.call_click ?? 0) + (events.whatsapp_click ?? 0) + (events.website_click ?? 0);

  const sponsoredCtr =
    sponsoredImpr > 0 ? `${((sponsoredClicks / sponsoredImpr) * 100).toFixed(1)}%` : "0.0%";
  const searchToProfile =
    searchImpr + sponsoredImpr > 0
      ? `${((profileViews / (searchImpr + sponsoredImpr)) * 100).toFixed(1)}%`
      : "0.0%";
  const profileToContact =
    profileViews > 0 ? `${((contactClicks / profileViews) * 100).toFixed(1)}%` : "0.0%";

  const kpis = [
    { label: "Search Impressions", val: searchImpr },
    { label: "Sponsored Impressions", val: sponsoredImpr },
    { label: "Sponsored Clicks", val: sponsoredClicks },
    { label: "Sponsored CTR", val: sponsoredCtr },
    { label: "Profile Views", val: profileViews },
    { label: "Contact Actions", val: contactClicks },
    { label: "Search → Profile", val: searchToProfile },
    { label: "Profile → Contact", val: profileToContact },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Platform Analytics &amp; Funnel</h1>
        <p className="mt-1 text-sm text-slate-600">
          Distinguishes search impressions, sponsored impressions/clicks, profile views, and
          customer contact actions (phone, WhatsApp, website).
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {kpis.map((k) => (
          <Card key={k.label}>
            <CardContent className="p-5">
              <div className="text-xs font-medium text-slate-500">{k.label}</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">{k.val}</div>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Events Breakdown</CardTitle>
          <CardDescription>
            Contact clicks measure customer tap actions, not completed offline enquiries or sales.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-2 sm:grid-cols-3">
            {Object.entries(events).map(([key, val]) => (
              <div
                key={key}
                className="flex items-center justify-between rounded-lg border bg-slate-50 px-3 py-2 text-xs"
              >
                <span className="font-medium text-slate-700">{key}</span>
                <span className="font-bold text-slate-900">{val}</span>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
