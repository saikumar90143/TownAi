"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Check, Plus, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { merchantFetch, type CategoryRef, type TagRef } from "@/features/merchant/api";

export function TagModerationPanel() {
  const [tags, setTags] = useState<TagRef[]>([]);
  const [categories, setCategories] = useState<CategoryRef[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("pending");
  const [nameEn, setNameEn] = useState("");
  const [nameTe, setNameTe] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const qs = statusFilter ? `?status=${statusFilter}` : "";
      const [tList, cList] = await Promise.all([
        merchantFetch<TagRef[]>(`/admin/tags${qs}`),
        merchantFetch<CategoryRef[]>("/categories"),
      ]);
      setTags(tList);
      setCategories(cList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tags.");
    }
  }, [statusFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await merchantFetch("/admin/tags", {
        method: "POST",
        body: JSON.stringify({
          name_en: nameEn.trim(),
          name_te: nameTe.trim() || null,
          category_id: categoryId || null,
        }),
      });
      setNameEn("");
      setNameTe("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create tag.");
    }
  }

  async function handleModerate(tagId: string, nextStatus: "approved" | "rejected" | "inactive") {
    setError(null);
    try {
      await merchantFetch(`/admin/tags/${tagId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update tag.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Search Tags &amp; Keywords Moderation</h1>
        <p className="mt-1 text-sm text-slate-600">
          Approve owner-suggested multilingual tags, reject spam/competitor keywords, or add
          category suggestions.
        </p>
      </div>

      {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Add Approved Search Tag</CardTitle>
          <CardDescription>
            Immediately available for businesses to pick during onboarding.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleCreate(e)} className="grid gap-3 sm:grid-cols-4">
            <Input
              value={nameEn}
              onChange={(e) => setNameEn(e.target.value)}
              placeholder="English keyword (e.g., Chicken Biryani)"
              required
            />
            <Input
              value={nameTe}
              onChange={(e) => setNameTe(e.target.value)}
              placeholder="Telugu (e.g., చికెన్ బిర్యానీ)"
            />
            <select
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value)}
              className="h-10 rounded-md border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="">All Categories</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name_en}
                </option>
              ))}
            </select>
            <Button type="submit">
              <Plus className="mr-1.5 h-4 w-4" /> Create Tag
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-base">Tags ({tags.length})</CardTitle>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-9 rounded-md border border-slate-300 bg-white px-2 text-xs"
          >
            <option value="pending">Pending Approval</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="inactive">Inactive</option>
            <option value="">All</option>
          </select>
        </CardHeader>
        <CardContent>
          {tags.length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-500">No tags in this view.</p>
          ) : (
            <ul className="divide-y text-sm">
              {tags.map((t) => (
                <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-slate-900">{t.name_en}</span>
                    {t.name_te && <span className="text-slate-600">({t.name_te})</span>}
                    <Badge variant="outline">{t.status}</Badge>
                  </div>
                  <div className="flex gap-1.5">
                    {t.status !== "approved" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => void handleModerate(t.id, "approved")}
                      >
                        <Check className="mr-1 h-3.5 w-3.5 text-emerald-600" /> Approve
                      </Button>
                    )}
                    {t.status !== "rejected" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        className="text-red-600"
                        onClick={() => void handleModerate(t.id, "rejected")}
                      >
                        <X className="mr-1 h-3.5 w-3.5" /> Reject
                      </Button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
