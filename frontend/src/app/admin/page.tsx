"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { Card } from "@/components/ui/card";
import { merchantFetch } from "@/features/merchant/api";

interface AdminOverview {
  pending_businesses: number;
  published_businesses: number;
  pending_verifications: number;
  pending_reviews: number;
  open_reports: number;
  draft_offers: number;
  active_subscriptions: number;
  captured_revenue_paise: number;
  recent_admin_actions: number;
}

export default function AdminOverviewPage() {
  const [data, setData] = useState<AdminOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    merchantFetch<AdminOverview>("/admin/overview")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Admin access required."));
  }, []);

  const cards = data
    ? [
        { label: "Pending Businesses", value: data.pending_businesses, href: "/admin/approvals" },
        {
          label: "Published Businesses",
          value: data.published_businesses,
          href: "/admin/approvals",
        },
        {
          label: "Pending Verifications",
          value: data.pending_verifications,
          href: "/admin/verifications",
        },
        { label: "Pending Reviews", value: data.pending_reviews, href: "/admin/reviews" },
        { label: "Open Reports", value: data.open_reports, href: "/admin/reports" },
        { label: "Draft Offers", value: data.draft_offers, href: "/admin/offers" },
        {
          label: "Active Subscriptions",
          value: data.active_subscriptions,
          href: "/admin/subscriptions",
        },
        {
          label: "Captured Revenue",
          value: `₹${(data.captured_revenue_paise / 100).toFixed(0)}`,
          href: "/admin/payments",
        },
        {
          label: "Admin Actions (24h)",
          value: data.recent_admin_actions,
          href: "/admin/audit-logs",
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Admin Overview</h1>
        <p className="text-sm text-muted-foreground">
          Platform moderation queues, monetization health, and 24-hour audit activity.
        </p>
      </div>

      {error ? (
        <Card className="p-6 text-sm text-rose-600" role="alert">
          {error}
        </Card>
      ) : !data ? (
        <Card className="p-6 text-sm text-muted-foreground">Loading overview metrics...</Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {cards.map((c) => (
            <Link key={c.label} href={c.href} className="block">
              <Card className="p-5 transition-colors hover:border-primary/40">
                <p className="text-xs font-medium text-muted-foreground">{c.label}</p>
                <p className="mt-2 text-2xl font-bold text-foreground">{c.value}</p>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
