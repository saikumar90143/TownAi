"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  History,
  Loader2,
  Pause,
  Play,
  Plus,
  Search,
  XCircle,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { merchantFetch, type CategoryRef, type TownRef } from "@/features/merchant/api";

interface PlacementSlotDTO {
  position: number;
  slot_status:
    | "available"
    | "occupied"
    | "pending_approval"
    | "active"
    | "paused"
    | "expired"
    | "payment_pending";
  placement_id: string | null;
  campaign_id: string | null;
  business_id: string | null;
  business_name: string | null;
  campaign_title: string | null;
  starts_at: string | null;
  ends_at: string | null;
  impressions: number;
  clicks: number;
  profile_views: number;
  contact_clicks: number;
  allow_parent_fallback: boolean;
}

interface PositionBoardResponse {
  town_id: string;
  town_timezone: string;
  category_id: string;
  subcategory_id: string | null;
  evaluated_at: string;
  slots: PlacementSlotDTO[];
}

interface EligibleBusinessDTO {
  business_id: string;
  name_en: string;
  name_te: string | null;
  is_verified: boolean;
  subscription_tier: string;
  subscription_status: string;
  payment_confirmed: boolean;
  eligible_for_sponsored: boolean;
  priority_rank: number;
  has_active_placement_in_scope: boolean;
}

interface CampaignHistoryResponse {
  campaign_id: string;
  title: string;
  status: string;
  impressions: number;
  clicks: number;
  profile_views: number;
  call_clicks: number;
  whatsapp_clicks: number;
  website_clicks: number;
  audit_logs: Array<{
    id: string;
    action: string;
    reason: string | null;
    created_at: string;
  }>;
}

const STATUS_STYLE: Record<PlacementSlotDTO["slot_status"], string> = {
  available: "bg-slate-100 text-slate-700 border-slate-300",
  active: "bg-emerald-50 text-emerald-800 border-emerald-300",
  occupied: "bg-blue-50 text-blue-800 border-blue-300",
  pending_approval: "bg-amber-50 text-amber-800 border-amber-300",
  paused: "bg-orange-50 text-orange-800 border-orange-300",
  expired: "bg-slate-100 text-slate-500 border-slate-200",
  payment_pending: "bg-red-50 text-red-700 border-red-300",
};

const STATUS_LABEL: Record<PlacementSlotDTO["slot_status"], string> = {
  available: "Available",
  active: "Active",
  occupied: "Occupied",
  pending_approval: "Pending Approval",
  paused: "Paused",
  expired: "Expired",
  payment_pending: "Payment Pending",
};

export function SponsoredManager() {
  const [towns, setTowns] = useState<TownRef[]>([]);
  const [categories, setCategories] = useState<CategoryRef[]>([]);
  const [townId, setTownId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [subcategoryId, setSubcategoryId] = useState("");

  const [board, setBoard] = useState<PositionBoardResponse | null>(null);
  const [eligible, setEligible] = useState<EligibleBusinessDTO[]>([]);
  const [bizSearch, setBizSearch] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Assign form state
  const [assignPos, setAssignPos] = useState<number>(1);
  const [selectedBizId, setSelectedBizId] = useState("");
  const [title, setTitle] = useState("");
  const [startsAt, setStartsAt] = useState(() => new Date().toISOString().slice(0, 16));
  const [endsAt, setEndsAt] = useState(() =>
    new Date(Date.now() + 30 * 24 * 3600 * 1000).toISOString().slice(0, 16),
  );
  const [replaceExisting, setReplaceExisting] = useState(false);
  const [allowParentFallback, setAllowParentFallback] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // History modal/panel
  const [history, setHistory] = useState<CampaignHistoryResponse | null>(null);

  const rootCategories = useMemo(
    () => categories.filter((c) => !c.parent_id),
    [categories],
  );
  const subcategories = useMemo(
    () => categories.filter((c) => c.parent_id && c.parent_id === categoryId),
    [categories, categoryId],
  );

  useEffect(() => {
    Promise.all([
      merchantFetch<TownRef[]>("/towns"),
      merchantFetch<CategoryRef[]>("/categories"),
    ])
      .then(([tList, cList]) => {
        setTowns(tList);
        setCategories(cList);
        if (tList[0]) setTownId(tList[0].id);
        const firstRoot = cList.find((c) => !c.parent_id) ?? cList[0];
        if (firstRoot) setCategoryId(firstRoot.id);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load reference data."));
  }, []);

  const refreshBoard = useCallback(async () => {
    if (!townId || !categoryId) return;
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams({ town_id: townId, category_id: categoryId });
      if (subcategoryId) qs.set("subcategory_id", subcategoryId);
      const eqs = new URLSearchParams(qs);
      if (bizSearch.trim()) eqs.set("q", bizSearch.trim());

      const [boardRes, eligRes] = await Promise.all([
        merchantFetch<PositionBoardResponse>(`/admin/sponsored/positions?${qs.toString()}`),
        merchantFetch<EligibleBusinessDTO[]>(
          `/admin/sponsored/eligible-businesses?${eqs.toString()}`,
        ),
      ]);
      setBoard(boardRes);
      setEligible(eligRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sponsored positions.");
    } finally {
      setLoading(false);
    }
  }, [townId, categoryId, subcategoryId, bizSearch]);

  useEffect(() => {
    void refreshBoard();
  }, [refreshBoard]);

  async function handleAssign(e: FormEvent) {
    e.preventDefault();
    if (!townId || !categoryId || !selectedBizId || !title.trim()) {
      setError("Select a business and enter a campaign title.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setSuccessMsg(null);
    try {
      await merchantFetch("/admin/sponsored/placements", {
        method: "POST",
        body: JSON.stringify({
          town_id: townId,
          category_id: categoryId,
          subcategory_id: subcategoryId || null,
          business_id: selectedBizId,
          position: assignPos,
          title: title.trim(),
          starts_at: new Date(startsAt).toISOString(),
          ends_at: new Date(endsAt).toISOString(),
          activate_immediately: true,
          replace_existing: replaceExisting,
          allow_parent_fallback: allowParentFallback,
        }),
      });
      setSuccessMsg(`Assigned position #${assignPos} successfully.`);
      setTitle("");
      setSelectedBizId("");
      setReplaceExisting(false);
      await refreshBoard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Placement assignment failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSlotAction(
    placementId: string,
    nextStatus: "active" | "paused" | "cancelled",
  ) {
    setError(null);
    setSuccessMsg(null);
    try {
      await merchantFetch(`/admin/sponsored/placements/${placementId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus, reason: `Admin set status to ${nextStatus}` }),
      });
      setSuccessMsg(`Placement updated to ${nextStatus}.`);
      await refreshBoard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update placement.");
    }
  }

  async function handleOpenHistory(campaignId: string) {
    try {
      const h = await merchantFetch<CampaignHistoryResponse>(
        `/admin/sponsored/campaigns/${campaignId}/history`,
      );
      setHistory(h);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load campaign history.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Sponsored Search Management</h1>
        <p className="mt-1 text-sm text-slate-600">
          Manage independent Top-5 sponsored positions per town and category. Every assignment
          enforces business approval, category membership, payment eligibility, and overlap locks.
        </p>
      </div>

      {/* Scope Filters */}
      <Card>
        <CardContent className="grid gap-4 pt-6 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Town</label>
            <select
              value={townId}
              onChange={(e) => setTownId(e.target.value)}
              className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
            >
              {towns.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name_en}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Category</label>
            <select
              value={categoryId}
              onChange={(e) => {
                setCategoryId(e.target.value);
                setSubcategoryId("");
              }}
              className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
            >
              {rootCategories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name_en}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Subcategory (optional)
            </label>
            <select
              value={subcategoryId}
              onChange={(e) => setSubcategoryId(e.target.value)}
              disabled={subcategories.length === 0}
              className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm disabled:bg-slate-100"
            >
              <option value="">All / Category-level slots (1–5)</option>
              {subcategories.map((sc) => (
                <option key={sc.id} value={sc.id}>
                  {sc.name_en}
                </option>
              ))}
            </select>
          </div>
        </CardContent>
      </Card>

      {error && (
        <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}
      {successMsg && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          {successMsg}
        </div>
      )}

      {/* Positions 1-5 Cards */}
      <div className="grid gap-4 md:grid-cols-5">
        {(board?.slots ?? []).map((slot) => (
          <Card key={slot.position} className="flex flex-col justify-between">
            <CardHeader className="p-4 pb-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wide text-slate-500">
                  Position #{slot.position}
                </span>
                <span
                  className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${STATUS_STYLE[slot.slot_status]}`}
                >
                  {STATUS_LABEL[slot.slot_status]}
                </span>
              </div>
              <CardTitle className="mt-2 text-sm">
                {slot.business_name ?? "Open Slot"}
              </CardTitle>
              {slot.campaign_title && (
                <CardDescription className="truncate text-xs">
                  {slot.campaign_title}
                </CardDescription>
              )}
            </CardHeader>
            <CardContent className="space-y-3 p-4 pt-2 text-xs">
              {slot.placement_id ? (
                <>
                  <div className="grid grid-cols-2 gap-1 rounded-md bg-slate-50 p-2 text-[11px] text-slate-600">
                    <span>Impr: {slot.impressions}</span>
                    <span>Clicks: {slot.clicks}</span>
                    <span>Views: {slot.profile_views}</span>
                    <span>Contacts: {slot.contact_clicks}</span>
                  </div>
                  {slot.ends_at && (
                    <p className="text-[11px] text-slate-500">
                      Ends: {new Date(slot.ends_at).toLocaleDateString()}
                    </p>
                  )}
                  <div className="flex flex-wrap gap-1.5">
                    {slot.slot_status === "active" ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-7 px-2 text-xs"
                        onClick={() => void handleSlotAction(slot.placement_id!, "paused")}
                      >
                        <Pause className="mr-1 h-3 w-3" /> Pause
                      </Button>
                    ) : (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-7 px-2 text-xs"
                        onClick={() => void handleSlotAction(slot.placement_id!, "active")}
                      >
                        <Play className="mr-1 h-3 w-3" /> Activate
                      </Button>
                    )}
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      className="h-7 px-2 text-xs text-red-600"
                      onClick={() => void handleSlotAction(slot.placement_id!, "cancelled")}
                    >
                      <XCircle className="mr-1 h-3 w-3" /> Cancel
                    </Button>
                    {slot.campaign_id && (
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        className="h-7 px-2 text-xs"
                        onClick={() => void handleOpenHistory(slot.campaign_id!)}
                      >
                        <History className="mr-1 h-3 w-3" /> Audit
                      </Button>
                    )}
                  </div>
                </>
              ) : (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="w-full"
                  onClick={() => setAssignPos(slot.position)}
                >
                  <Plus className="mr-1 h-3.5 w-3.5" /> Assign Slot #{slot.position}
                </Button>
              )}
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Assign / Replace Placement Form + Eligible Businesses */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Assign Sponsored Position</CardTitle>
            <CardDescription>
              Schedule a paid, eligible business into Position 1–5.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={(e) => void handleAssign(e)} className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Position (1–5)
                  </label>
                  <select
                    value={assignPos}
                    onChange={(e) => setAssignPos(Number(e.target.value))}
                    className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
                  >
                    {[1, 2, 3, 4, 5].map((p) => (
                      <option key={p} value={p}>
                        Position #{p}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Campaign Title
                  </label>
                  <Input
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="e.g., Festive Category Spotlight"
                    required
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Selected Business
                </label>
                <select
                  value={selectedBizId}
                  onChange={(e) => setSelectedBizId(e.target.value)}
                  className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
                  required
                >
                  <option value="">Choose eligible business from list...</option>
                  {eligible.map((b) => (
                    <option key={b.business_id} value={b.business_id}>
                      {b.name_en} — {b.subscription_tier}{" "}
                      {b.eligible_for_sponsored ? "(Eligible)" : "(Payment Required)"}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Starts At
                  </label>
                  <Input
                    type="datetime-local"
                    value={startsAt}
                    onChange={(e) => setStartsAt(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">Ends At</label>
                  <Input
                    type="datetime-local"
                    value={endsAt}
                    onChange={(e) => setEndsAt(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div className="flex flex-col gap-2 text-xs text-slate-700">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={replaceExisting}
                    onChange={(e) => setReplaceExisting(e.target.checked)}
                    className="h-4 w-4 accent-teal-600"
                  />
                  Replace existing active placement in Position #{assignPos} if occupied
                </label>
                {!subcategoryId && (
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={allowParentFallback}
                      onChange={(e) => setAllowParentFallback(e.target.checked)}
                      className="h-4 w-4 accent-teal-600"
                    />
                    Allow parent-category fallback on matching subcategory queries
                  </label>
                )}
              </div>

              <Button type="submit" disabled={submitting} className="w-full">
                {submitting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                Approve &amp; Activate Position #{assignPos}
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Eligible Businesses Lookup */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Eligible Businesses in Category</CardTitle>
            <CardDescription>
              Sorted by subscription priority suggestion. Admin has final override control.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex gap-2">
              <Input
                value={bizSearch}
                onChange={(e) => setBizSearch(e.target.value)}
                placeholder="Search businesses by name..."
              />
              <Button type="button" variant="outline" onClick={() => void refreshBoard()}>
                <Search className="h-4 w-4" />
              </Button>
            </div>
            {loading ? (
              <p className="py-6 text-center text-xs text-slate-500">Loading businesses...</p>
            ) : eligible.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-500">
                No published businesses found in this town and category.
              </p>
            ) : (
              <ul className="max-h-72 divide-y overflow-y-auto rounded-lg border border-slate-200 text-xs">
                {eligible.map((b) => (
                  <li key={b.business_id} className="flex items-center justify-between gap-2 p-3">
                    <div className="min-w-0">
                      <p className="truncate font-semibold text-slate-900">{b.name_en}</p>
                      <div className="mt-1 flex flex-wrap gap-1.5">
                        <Badge variant="outline">{b.subscription_tier}</Badge>
                        {b.eligible_for_sponsored ? (
                          <Badge variant="verified">Eligible</Badge>
                        ) : (
                          <Badge variant="outline">Payment Needed</Badge>
                        )}
                        {b.has_active_placement_in_scope && (
                          <Badge variant="default">
                            <Award className="mr-1 h-3 w-3" /> Active Slot
                          </Badge>
                        )}
                      </div>
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setSelectedBizId(b.business_id);
                        setTitle(`${b.name_en} — Category Spotlight`);
                      }}
                    >
                      Select
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Audit History Panel */}
      {history && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-base">Campaign Performance &amp; Audit History</CardTitle>
              <CardDescription>{history.title}</CardDescription>
            </div>
            <Button type="button" variant="ghost" size="sm" onClick={() => setHistory(null)}>
              Close
            </Button>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
              {[
                { label: "Impressions", val: history.impressions },
                { label: "Clicks", val: history.clicks },
                { label: "Profile Views", val: history.profile_views },
                { label: "Phone Clicks", val: history.call_clicks },
                { label: "WhatsApp", val: history.whatsapp_clicks },
                { label: "Website", val: history.website_clicks },
              ].map((m) => (
                <div key={m.label} className="rounded-lg border bg-slate-50 p-3 text-center">
                  <div className="text-lg font-bold text-slate-900">{m.val}</div>
                  <div className="text-[11px] text-slate-500">{m.label}</div>
                </div>
              ))}
            </div>
            <ul className="divide-y rounded-lg border text-xs">
              {history.audit_logs.map((log) => (
                <li key={log.id} className="flex flex-wrap items-center justify-between gap-2 p-2.5">
                  <div>
                    <span className="font-semibold text-slate-800">{log.action}</span>
                    {log.reason && <span className="ml-2 text-slate-600">— {log.reason}</span>}
                  </div>
                  <span className="text-slate-400">
                    {new Date(log.created_at).toLocaleString()}
                  </span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
