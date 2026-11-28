"use client";

import { useState, type FormEvent } from "react";
import { Loader2, Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { merchantFetch, type CategoryRef, type TownRef } from "@/features/merchant/api";

export interface Step1Values {
  townId: string;
  nameEn: string;
  nameTe: string;
  shortDescriptionEn: string;
  primaryCategoryId: string;
  secondaryCategoryIds: string[];
  primaryPhone: string;
  email: string;
}

interface Step1IdentityProps {
  towns: TownRef[];
  categories: CategoryRef[];
  initialValues: Step1Values;
  isExistingDraft: boolean;
  verifiedAccountPhone?: string | null;
  saving: boolean;
  onSave: (values: Step1Values) => Promise<void>;
}

export function Step1Identity({
  towns,
  categories,
  initialValues,
  isExistingDraft,
  verifiedAccountPhone,
  saving,
  onSave,
}: Step1IdentityProps) {
  const [values, setValues] = useState<Step1Values>(initialValues);
  const [error, setError] = useState<string | null>(null);
  const [showSuggest, setShowSuggest] = useState(false);
  const [suggestEn, setSuggestEn] = useState("");
  const [suggestTe, setSuggestTe] = useState("");
  const [suggestBusy, setSuggestBusy] = useState(false);
  const [suggestMsg, setSuggestMsg] = useState<string | null>(null);

  async function handleSuggestCategory() {
    if (suggestEn.trim().length < 2) {
      setSuggestMsg("Please enter a category name (at least 2 characters).");
      return;
    }
    setSuggestBusy(true);
    setSuggestMsg(null);
    try {
      const res = await merchantFetch<{
        id: string;
        name_en: string;
        is_active: boolean;
        already_exists: boolean;
        message: string;
      }>("/categories/suggest", {
        method: "POST",
        body: JSON.stringify({
          name_en: suggestEn.trim(),
          name_te: suggestTe.trim() || null,
        }),
      });
      setSuggestMsg(res.message);
      setSuggestEn("");
      setSuggestTe("");
      if (res.is_active) {
        setValues((p) => ({ ...p, primaryCategoryId: res.id }));
      } else if (!values.primaryCategoryId) {
        const fallback = categories.find(
          (c) => c.slug.includes("other") || c.name_en.toLowerCase().includes("other"),
        );
        if (fallback) {
          setValues((p) => ({ ...p, primaryCategoryId: fallback.id }));
        }
      }
    } catch (err) {
      setSuggestMsg(err instanceof Error ? err.message : "Could not submit category suggestion.");
    } finally {
      setSuggestBusy(false);
    }
  }

  function toggleSecondary(catId: string) {
    if (catId === values.primaryCategoryId) return;
    setValues((prev) => {
      if (prev.secondaryCategoryIds.includes(catId)) {
        return {
          ...prev,
          secondaryCategoryIds: prev.secondaryCategoryIds.filter((id) => id !== catId),
        };
      }
      if (prev.secondaryCategoryIds.length >= 4) return prev;
      return { ...prev, secondaryCategoryIds: [...prev.secondaryCategoryIds, catId] };
    });
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!values.townId) {
      setError("Please select your operating town.");
      return;
    }
    if (values.nameEn.trim().length < 2) {
      setError("Business name in English must be at least 2 characters.");
      return;
    }
    if (values.shortDescriptionEn.trim().length < 10) {
      setError("Please enter a business description of at least 10 characters.");
      return;
    }
    if (!values.primaryCategoryId) {
      setError("Please select a primary business category.");
      return;
    }
    if (values.primaryPhone.trim()) {
      const cleaned = values.primaryPhone.replace(/[\s\-()]+/g, "").trim();
      const normalized = /^[6-9]\d{9}$/.test(cleaned)
        ? `+91${cleaned}`
        : /^0[6-9]\d{9}$/.test(cleaned)
          ? `+91${cleaned.slice(1)}`
          : /^91[6-9]\d{9}$/.test(cleaned)
            ? `+${cleaned}`
            : cleaned;
      if (!/^\+[1-9]\d{7,14}$/.test(normalized)) {
        setError("Enter a valid 10-digit mobile number or E.164 format (e.g., +919876543210).");
        return;
      }
      await onSave({ ...values, primaryPhone: normalized });
      return;
    }
    await onSave(values);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Step 1: Business Identity</CardTitle>
        <CardDescription>
          Tell customers who you are. Your public business contact number is stored separately from
          your verified account phone
          {verifiedAccountPhone ? ` (${verifiedAccountPhone})` : ""}.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-5">
          {!isExistingDraft && (
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Operating Town *
              </label>
              <select
                value={values.townId}
                onChange={(e) => setValues((p) => ({ ...p, townId: e.target.value }))}
                className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
                required
              >
                <option value="">Select town...</option>
                {towns.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name_en} {t.name_te ? `(${t.name_te})` : ""}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Business Name (English) *
              </label>
              <Input
                value={values.nameEn}
                onChange={(e) => setValues((p) => ({ ...p, nameEn: e.target.value }))}
                placeholder="e.g., Sri Lakshmi Family Restaurant"
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Business Name (Telugu — optional)
              </label>
              <Input
                value={values.nameTe}
                onChange={(e) => setValues((p) => ({ ...p, nameTe: e.target.value }))}
                placeholder="ఉదా: శ్రీ లక్ష్మి ఫ్యామిలీ రెస్టారెంట్"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Business Description *
            </label>
            <textarea
              value={values.shortDescriptionEn}
              onChange={(e) => setValues((p) => ({ ...p, shortDescriptionEn: e.target.value }))}
              rows={3}
              required
              placeholder="Describe what your business offers, key specialties, and who you serve..."
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
            />
          </div>

          <div>
            <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
              <label className="block text-xs font-semibold text-slate-700">
                Primary Business Category *
              </label>
              <button
                type="button"
                onClick={() => setShowSuggest((v) => !v)}
                className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:underline"
              >
                <Plus className="h-3.5 w-3.5" />
                {showSuggest ? "Close category request" : "Can't find your category? Add / Request"}
              </button>
            </div>
            <select
              value={values.primaryCategoryId}
              onChange={(e) => {
                const nextPrimary = e.target.value;
                setValues((p) => ({
                  ...p,
                  primaryCategoryId: nextPrimary,
                  secondaryCategoryIds: p.secondaryCategoryIds.filter((id) => id !== nextPrimary),
                }));
              }}
              className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
              required
            >
              <option value="">Choose primary category...</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name_en} {c.name_te ? `(${c.name_te})` : ""}
                </option>
              ))}
            </select>

            {showSuggest && (
              <div className="mt-3 space-y-2 rounded-lg border border-teal-200 bg-teal-50/50 p-3">
                <p className="text-xs font-medium text-teal-900">
                  Suggest a missing category for moderator approval
                </p>
                <div className="grid gap-2 sm:grid-cols-12">
                  <Input
                    value={suggestEn}
                    onChange={(e) => setSuggestEn(e.target.value)}
                    placeholder="Category name (English, e.g., Pet Care)"
                    className="h-9 bg-white text-xs sm:col-span-5"
                  />
                  <Input
                    value={suggestTe}
                    onChange={(e) => setSuggestTe(e.target.value)}
                    placeholder="తెలుగు పేరు (optional)"
                    className="h-9 bg-white text-xs sm:col-span-4"
                  />
                  <Button
                    type="button"
                    size="sm"
                    disabled={suggestBusy}
                    onClick={() => void handleSuggestCategory()}
                    className="h-9 sm:col-span-3"
                  >
                    {suggestBusy && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />}
                    Submit Request
                  </Button>
                </div>
                {suggestMsg && <p className="text-xs text-teal-900">{suggestMsg}</p>}
              </div>
            )}
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label className="text-xs font-semibold text-slate-700">
                Secondary Categories (optional, up to 4 — max 5 total)
              </label>
              <span className="text-xs text-slate-500">
                {(values.primaryCategoryId ? 1 : 0) + values.secondaryCategoryIds.length}/5 selected
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              {categories
                .filter((c) => c.id !== values.primaryCategoryId)
                .map((c) => {
                  const active = values.secondaryCategoryIds.includes(c.id);
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => toggleSecondary(c.id)}
                      className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                        active
                          ? "border-teal-600 bg-teal-600 text-white"
                          : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      {c.name_en}
                    </button>
                  );
                })}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Public Business Contact Phone (E.164)
              </label>
              <Input
                value={values.primaryPhone}
                onChange={(e) => setValues((p) => ({ ...p, primaryPhone: e.target.value }))}
                placeholder="+919876543210"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Business Email (optional)
              </label>
              <Input
                type="email"
                value={values.email}
                onChange={(e) => setValues((p) => ({ ...p, email: e.target.value }))}
                placeholder="hello@yourbusiness.in"
              />
            </div>
          </div>

          {error && <p className="text-sm font-medium text-red-600">{error}</p>}

          <div className="flex justify-end pt-2">
            <Button type="submit" disabled={saving}>
              {saving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              Save &amp; Continue to Location
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
