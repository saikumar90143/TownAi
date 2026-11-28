"use client";

import { use, useCallback, useEffect, useState } from "react";
import { Download } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { AdminAnalyticsDashboard } from "@/features/admin/components/AdminAnalyticsDashboard";
import { BusinessApprovalsPanel } from "@/features/admin/components/BusinessApprovalsPanel";
import { CategoryAttributesManager } from "@/features/admin/components/CategoryAttributesManager";
import { SponsoredManager } from "@/features/admin/components/SponsoredManager";
import { TagModerationPanel } from "@/features/admin/components/TagModerationPanel";
import { merchantFetch } from "@/features/merchant/api";
import { env } from "@/lib/env";

interface SectionConfig {
  title: string;
  endpoint: string;
  searchable?: boolean;
  exportCsvUrl?: string;
}

const SECTIONS: Record<string, SectionConfig> = {
  approvals: {
    title: "Business Approvals",
    endpoint: "/admin/businesses?status=pending_review",
    searchable: true,
  },
  verifications: { title: "Business Verification Queue", endpoint: "/admin/verifications" },
  users: { title: "User Management", endpoint: "/admin/users", searchable: true },
  roles: { title: "Role Management (Super Admin)", endpoint: "/admin/roles" },
  categories: { title: "Category Management", endpoint: "/categories" },
  towns: { title: "Town & Area Management", endpoint: "/towns" },
  reviews: { title: "Review Moderation", endpoint: "/admin/reviews?status=pending" },
  reports: { title: "Report Management", endpoint: "/admin/reports?status=open" },
  offers: { title: "Offer Moderation", endpoint: "/admin/offers?status=draft" },
  campaigns: { title: "Sponsored Campaigns", endpoint: "/admin/campaigns" },
  subscriptions: { title: "Subscription Management", endpoint: "/admin/subscriptions" },
  payments: { title: "Payment Records", endpoint: "/admin/payments" },
  analytics: { title: "Platform Analytics & Admin Activity", endpoint: "/admin/analytics" },
  "audit-logs": {
    title: "Audit Logs",
    endpoint: "/admin/audit-logs",
    exportCsvUrl: `${env.apiBaseUrl}/admin/exports/audit-logs`,
  },
};

export default function AdminSectionPage({ params }: { params: Promise<{ section: string }> }) {
  const { section } = use(params);

  if (section === "approvals") return <BusinessApprovalsPanel />;
  if (section === "campaigns") return <SponsoredManager />;
  if (section === "tags") return <TagModerationPanel />;
  if (section === "categories") return <CategoryAttributesManager />;
  if (section === "analytics") return <AdminAnalyticsDashboard />;

  return <GenericAdminSectionTable section={section} />;
}

function GenericAdminSectionTable({ section }: { section: string }) {
  const config = SECTIONS[section];

  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [rows, setRows] = useState<Array<Record<string, unknown>>>([]);
  const [rawObj, setRawObj] = useState<Record<string, unknown> | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!config) return;
    setError(null);
    const sep = config.endpoint.includes("?") ? "&" : "?";
    const qs = config.searchable && query.trim() ? `&q=${encodeURIComponent(query.trim())}` : "";
    const url =
      section === "analytics" || section === "categories" || section === "towns"
        ? config.endpoint
        : `${config.endpoint}${sep}page=${page}&page_size=20${qs}`;

    try {
      const data = await merchantFetch<unknown>(url);
      if (Array.isArray(data)) {
        setRows(data as Array<Record<string, unknown>>);
        setTotal(data.length);
        setRawObj(null);
      } else if (data && typeof data === "object" && "items" in data) {
        const paged = data as {
          items: Array<Record<string, unknown>>;
          pagination: { total_items: number };
        };
        setRows(paged.items);
        setTotal(paged.pagination.total_items);
        setRawObj(null);
      } else if (data && typeof data === "object") {
        setRawObj(data as Record<string, unknown>);
        setRows([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load admin data.");
    }
  }, [config, page, query, section]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!config) {
    return <Card className="p-6 text-sm text-rose-600">Unknown admin module: {section}</Card>;
  }

  const columns = rows[0] ? Object.keys(rows[0]).slice(0, 6) : [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold tracking-tight">{config.title}</h1>
        {config.exportCsvUrl ? (
          <a
            href={config.exportCsvUrl}
            className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-border bg-background px-3.5 text-xs font-semibold hover:bg-secondary"
          >
            <Download className="h-4 w-4" aria-hidden="true" />
            Export Audited CSV
          </a>
        ) : null}
      </div>

      {config.searchable ? (
        <div className="flex gap-2">
          <Input
            placeholder="Search..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(1);
            }}
            className="max-w-sm"
          />
          <Button type="button" variant="outline" onClick={() => void load()}>
            Refresh
          </Button>
        </div>
      ) : null}

      {error ? (
        <Card className="p-6 text-sm text-rose-600" role="alert">
          {error}
        </Card>
      ) : rawObj ? (
        <Card className="p-5">
          <pre className="overflow-x-auto text-xs text-foreground">
            {JSON.stringify(rawObj, null, 2)}
          </pre>
        </Card>
      ) : rows.length === 0 ? (
        <Card className="p-6 text-sm text-muted-foreground">No records found.</Card>
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-left text-xs sm:text-sm">
            <thead className="border-b border-border bg-slate-50 text-xs uppercase text-muted-foreground">
              <tr>
                {columns.map((col) => (
                  <th key={col} className="px-4 py-3 font-semibold">
                    {col.replace(/_/g, " ")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {rows.map((row, idx) => (
                <tr key={String(row.id ?? idx)} className="hover:bg-slate-50/70">
                  {columns.map((col) => (
                    <td key={col} className="max-w-[220px] truncate px-4 py-3 text-foreground">
                      {String(row[col] ?? "—")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <div className="flex items-center justify-between border-t border-border px-4 py-3 text-xs text-muted-foreground">
            <span>Total: {total}</span>
            <div className="flex gap-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </Button>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={page * 20 >= total}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
