"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Loader2, Search, XCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { merchantFetch } from "@/features/merchant/api";

interface AdminBusinessRow {
  id: string;
  name_en: string;
  slug: string;
  status: string;
  is_verified: boolean;
  town_id: string;
  created_at: string;
}

interface PagedBusinesses {
  items: AdminBusinessRow[];
  pagination: {
    page: number;
    page_size: number;
    total_items: number;
    total_pages: number;
    has_next: boolean;
  };
}

export function BusinessApprovalsPanel() {
  const [statusFilter, setStatusFilter] = useState<string>("pending_review");
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<AdminBusinessRow[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [notesById, setNotesById] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams({ page: "1", page_size: "30" });
      if (statusFilter) qs.set("status", statusFilter);
      if (query.trim()) qs.set("q", query.trim());
      const res = await merchantFetch<PagedBusinesses>(`/admin/businesses?${qs.toString()}`);
      setRows(res.items);
      setTotal(res.pagination.total_items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load businesses.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, query]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleDecision(businessId: string, decision: "approve" | "reject") {
    setBusyId(businessId);
    setError(null);
    setMessage(null);
    try {
      await merchantFetch(`/businesses/${businessId}/moderate`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          notes: notesById[businessId]?.trim() || null,
        }),
      });
      setMessage(
        decision === "approve"
          ? "Business approved and published! It is now eligible for search and sponsored placements."
          : "Business rejected and returned to draft.",
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Moderation action failed.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Business Approvals</h1>
        <p className="mt-1 text-sm text-slate-600">
          Review submitted business registrations. Approving publishes the business and marks it
          verified.
        </p>
      </div>

      {/* Filter Tabs & Search */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "pending_review", label: "Pending Review" },
            { id: "published", label: "Published" },
            { id: "draft", label: "Drafts" },
            { id: "", label: "All" },
          ].map((tab) => (
            <Button
              key={tab.id || "all"}
              type="button"
              size="sm"
              variant={statusFilter === tab.id ? "default" : "outline"}
              onClick={() => setStatusFilter(tab.id)}
            >
              {tab.label}
            </Button>
          ))}
        </div>

        <div className="flex gap-2">
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") void load();
            }}
            placeholder="Search business name..."
            className="h-9 w-56"
          />
          <Button type="button" size="sm" variant="outline" onClick={() => void load()}>
            <Search className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800">
          {message}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Businesses ({total})</CardTitle>
          <CardDescription>
            Showing {rows.length} of {total} matching listings.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="flex items-center justify-center py-8 text-sm text-slate-500">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Loading businesses...
            </div>
          ) : rows.length === 0 ? (
            <p className="py-8 text-center text-sm text-slate-500">
              No businesses found in this status.
            </p>
          ) : (
            <ul className="divide-y">
              {rows.map((biz) => (
                <li
                  key={biz.id}
                  className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">{biz.name_en}</span>
                      <Badge
                        variant={
                          biz.status === "published"
                            ? "verified"
                            : biz.status === "pending_review"
                              ? "demo"
                              : "outline"
                        }
                      >
                        {biz.status}
                      </Badge>
                    </div>
                    <p className="text-xs text-slate-500">
                      Slug: <code>{biz.slug}</code> · Created:{" "}
                      {new Date(biz.created_at).toLocaleString()}
                    </p>
                  </div>

                  {biz.status === "pending_review" && (
                    <div className="flex flex-wrap items-center gap-2">
                      <Input
                        value={notesById[biz.id] ?? ""}
                        onChange={(e) =>
                          setNotesById((prev) => ({ ...prev, [biz.id]: e.target.value }))
                        }
                        placeholder="Reviewer notes (optional)"
                        className="h-8 w-48 text-xs"
                      />
                      <Button
                        type="button"
                        size="sm"
                        disabled={busyId === biz.id}
                        onClick={() => void handleDecision(biz.id, "approve")}
                      >
                        {busyId === biz.id ? (
                          <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <CheckCircle2 className="mr-1.5 h-3.5 w-3.5" />
                        )}
                        Approve &amp; Publish
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="text-rose-600 hover:bg-rose-50 hover:text-rose-700"
                        disabled={busyId === biz.id}
                        onClick={() => void handleDecision(biz.id, "reject")}
                      >
                        <XCircle className="mr-1.5 h-3.5 w-3.5" />
                        Reject
                      </Button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
