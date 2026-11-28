"use client";

import { useState, type FormEvent } from "react";
import { CheckCircle2, Loader2, Trash2, Upload } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  merchantFetch,
  type CategoryAttributeRef,
  type MediaRecord,
} from "@/features/merchant/api";

export interface Step4Values {
  whatsappPhone: string;
  websiteUrl: string;
  instagramUrl: string;
  facebookUrl: string;
  priceRange: "" | "budget" | "moderate" | "premium" | "luxury";
  paymentMethods: string[];
  attributes: Record<string, unknown>;
}

interface Step4PresenceProps {
  businessId: string;
  categoryAttributes: CategoryAttributeRef[];
  media: MediaRecord[];
  initialValues: Step4Values;
  saving: boolean;
  submitting: boolean;
  onMediaChanged: () => Promise<void>;
  onBack: () => void;
  onSave: (values: Step4Values, submitAfterSave: boolean) => Promise<void>;
}

const PAYMENT_OPTIONS = [
  { id: "upi", label: "UPI" },
  { id: "cash", label: "Cash" },
  { id: "card", label: "Debit / Credit Card" },
  { id: "netbanking", label: "Net Banking" },
  { id: "wallet", label: "Mobile Wallets" },
];

export function Step4Presence({
  businessId,
  categoryAttributes,
  media,
  initialValues,
  saving,
  submitting,
  onMediaChanged,
  onBack,
  onSave,
}: Step4PresenceProps) {
  const [values, setValues] = useState<Step4Values>(initialValues);
  const [uploadingType, setUploadingType] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  function togglePayment(id: string) {
    setValues((p) => ({
      ...p,
      paymentMethods: p.paymentMethods.includes(id)
        ? p.paymentMethods.filter((m) => m !== id)
        : [...p.paymentMethods, id],
    }));
  }

  function setAttr(key: string, val: unknown) {
    setValues((p) => ({
      ...p,
      attributes: { ...p.attributes, [key]: val },
    }));
  }

  async function handleFileUpload(file: File | undefined, mediaType: "logo" | "cover" | "photo") {
    if (!file) return;
    setUploadingType(mediaType);
    setUploadError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("media_type", mediaType);
      formData.append("is_cover", mediaType === "cover" ? "true" : "false");
      await merchantFetch<MediaRecord>(`/businesses/${businessId}/media`, {
        method: "POST",
        body: formData,
      });
      await onMediaChanged();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploadingType(null);
    }
  }

  async function handleDeleteMedia(mediaId: string) {
    setUploadError(null);
    try {
      await merchantFetch(`/businesses/${businessId}/media/${mediaId}`, { method: "DELETE" });
      await onMediaChanged();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Delete failed.");
    }
  }

  async function handleSubmit(e: FormEvent, submitForReview: boolean) {
    e.preventDefault();
    await onSave(values, submitForReview);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Step 4: Business Presence &amp; Category Amenities</CardTitle>
        <CardDescription>
          Upload your branding photos, add contact links, payment methods, and category-specific
          amenities, then submit for moderator verification.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={(e) => void handleSubmit(e, true)} className="space-y-6">
          {/* Media Uploads */}
          <div className="space-y-3 rounded-xl border border-slate-200 p-4">
            <h3 className="text-sm font-semibold text-slate-900">
              Logo, Cover Image &amp; Gallery (JPEG/PNG/WebP, max 5 MB)
            </h3>
            <div className="grid gap-3 sm:grid-cols-3">
              {(["logo", "cover", "photo"] as const).map((mType) => (
                <label
                  key={mType}
                  className="flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-4 text-center text-xs font-medium text-slate-700 hover:border-teal-500 hover:bg-teal-50/40"
                >
                  {uploadingType === mType ? (
                    <Loader2 className="mb-1 h-5 w-5 animate-spin text-teal-600" />
                  ) : (
                    <Upload className="mb-1 h-5 w-5 text-teal-600" />
                  )}
                  <span className="capitalize">
                    Upload {mType === "photo" ? "Gallery Photo" : mType}
                  </span>
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    className="hidden"
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      e.target.value = "";
                      void handleFileUpload(file, mType);
                    }}
                  />
                </label>
              ))}
            </div>
            {uploadError && <p className="text-xs font-medium text-red-600">{uploadError}</p>}
            {media.length > 0 && (
              <ul className="divide-y rounded-lg border border-slate-200 text-xs">
                {media.map((m) => (
                  <li key={m.id} className="flex items-center justify-between px-3 py-2">
                    <div className="flex items-center gap-2 truncate">
                      <Badge variant="outline" className="capitalize">
                        {m.media_type}
                      </Badge>
                      <span className="truncate text-slate-600">{m.storage_key}</span>
                      {m.width_px && m.height_px && (
                        <span className="text-slate-400">
                          ({m.width_px}×{m.height_px})
                        </span>
                      )}
                    </div>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => void handleDeleteMedia(m.id)}
                      className="text-red-600"
                      aria-label="Delete media"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Contact & Social */}
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                WhatsApp Number (E.164)
              </label>
              <Input
                value={values.whatsappPhone}
                onChange={(e) => setValues((p) => ({ ...p, whatsappPhone: e.target.value }))}
                placeholder="+919876543210"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Website URL
              </label>
              <Input
                value={values.websiteUrl}
                onChange={(e) => setValues((p) => ({ ...p, websiteUrl: e.target.value }))}
                placeholder="https://yourbusiness.in"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Instagram URL
              </label>
              <Input
                value={values.instagramUrl}
                onChange={(e) => setValues((p) => ({ ...p, instagramUrl: e.target.value }))}
                placeholder="https://instagram.com/yourhandle"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Facebook URL (optional)
              </label>
              <Input
                value={values.facebookUrl}
                onChange={(e) => setValues((p) => ({ ...p, facebookUrl: e.target.value }))}
                placeholder="https://facebook.com/yourpage"
              />
            </div>
          </div>

          {/* Price Range & Payment Methods */}
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Price Range</label>
              <select
                value={values.priceRange}
                onChange={(e) =>
                  setValues((p) => ({
                    ...p,
                    priceRange: e.target.value as Step4Values["priceRange"],
                  }))
                }
                className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="">Select typical spend / price range...</option>
                <option value="budget">Budget — Under ₹200 (₹)</option>
                <option value="moderate">Moderate — ₹200 – ₹600 (₹₹)</option>
                <option value="premium">Premium — ₹600 – ₹1,500 (₹₹₹)</option>
                <option value="luxury">Luxury — ₹1,500+ (₹₹₹₹)</option>
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                Accepted Payment Methods
              </label>
              <div className="flex flex-wrap gap-2">
                {PAYMENT_OPTIONS.map((pm) => {
                  const active = values.paymentMethods.includes(pm.id);
                  return (
                    <button
                      key={pm.id}
                      type="button"
                      onClick={() => togglePayment(pm.id)}
                      className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                        active
                          ? "border-teal-600 bg-teal-600 text-white"
                          : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      {pm.label}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Dynamic Database-Driven Category Attributes */}
          {categoryAttributes.length > 0 && (
            <div className="space-y-3 rounded-xl border border-slate-200 p-4">
              <h3 className="text-sm font-semibold text-slate-900">
                Category Amenities &amp; Details
              </h3>
              <div className="grid gap-4 sm:grid-cols-2">
                {categoryAttributes.map((attr) => {
                  const currentVal = values.attributes[attr.key];
                  if (attr.value_type === "boolean") {
                    return (
                      <label
                        key={attr.id}
                        className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800"
                      >
                        <input
                          type="checkbox"
                          checked={Boolean(currentVal)}
                          onChange={(e) => setAttr(attr.key, e.target.checked)}
                          className="h-4 w-4 accent-teal-600"
                        />
                        <span>
                          {attr.label_en} {attr.label_te ? `(${attr.label_te})` : ""}
                        </span>
                      </label>
                    );
                  }
                  if (attr.value_type === "select" && attr.options?.length) {
                    return (
                      <div key={attr.id}>
                        <label className="mb-1 block text-xs font-semibold text-slate-700">
                          {attr.label_en}
                        </label>
                        <select
                          value={typeof currentVal === "string" ? currentVal : ""}
                          onChange={(e) => setAttr(attr.key, e.target.value || undefined)}
                          className="h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm"
                        >
                          <option value="">Select...</option>
                          {attr.options.map((opt) => (
                            <option key={opt} value={opt}>
                              {opt}
                            </option>
                          ))}
                        </select>
                      </div>
                    );
                  }
                  if (attr.value_type === "number") {
                    return (
                      <div key={attr.id}>
                        <label className="mb-1 block text-xs font-semibold text-slate-700">
                          {attr.label_en}
                        </label>
                        <Input
                          type="number"
                          value={typeof currentVal === "number" ? String(currentVal) : ""}
                          onChange={(e) =>
                            setAttr(
                              attr.key,
                              e.target.value === "" ? undefined : Number(e.target.value),
                            )
                          }
                        />
                      </div>
                    );
                  }
                  return (
                    <div key={attr.id}>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">
                        {attr.label_en}
                      </label>
                      <Input
                        value={typeof currentVal === "string" ? currentVal : ""}
                        onChange={(e) => setAttr(attr.key, e.target.value)}
                      />
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
            <Button type="button" variant="outline" onClick={onBack}>
              Back
            </Button>
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={saving || submitting}
                onClick={(e) => void handleSubmit(e, false)}
              >
                {saving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                Save Draft
              </Button>
              <Button type="submit" disabled={saving || submitting}>
                {submitting ? (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                ) : (
                  <CheckCircle2 className="mr-2 h-4 w-4" />
                )}
                Submit for Moderator Review
              </Button>
            </div>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
