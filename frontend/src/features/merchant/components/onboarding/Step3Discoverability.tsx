"use client";

import { useState, type FormEvent } from "react";
import { Loader2, Plus, Sparkles, Tag as TagIcon, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type { BusinessTagRecord, TagRef } from "@/features/merchant/api";

export interface SimpleItemDraft {
  nameEn: string;
  nameTe: string;
  priceRupees: string;
}

export interface SuggestedTagDraft {
  nameEn: string;
  nameTe: string;
  transliteration: string;
}

export interface Step3Values {
  services: SimpleItemDraft[];
  specialties: SimpleItemDraft[];
  selectedTagIds: string[];
  suggestedTags: SuggestedTagDraft[];
}

interface Step3DiscoverabilityProps {
  suggestedCategoryTags: TagRef[];
  existingBusinessTags: BusinessTagRecord[];
  initialValues: Step3Values;
  saving: boolean;
  onBack: () => void;
  onSave: (values: Step3Values) => Promise<void>;
}

const MAX_TAGS = 10;

export function Step3Discoverability({
  suggestedCategoryTags,
  existingBusinessTags,
  initialValues,
  saving,
  onBack,
  onSave,
}: Step3DiscoverabilityProps) {
  const [values, setValues] = useState<Step3Values>(initialValues);
  const [newTagEn, setNewTagEn] = useState("");
  const [newTagTe, setNewTagTe] = useState("");
  const [newTagTranslit, setNewTagTranslit] = useState("");
  const [error, setError] = useState<string | null>(null);

  const totalTags = values.selectedTagIds.length + values.suggestedTags.length;

  function toggleTag(tagId: string) {
    setValues((p) => {
      if (p.selectedTagIds.includes(tagId)) {
        return { ...p, selectedTagIds: p.selectedTagIds.filter((id) => id !== tagId) };
      }
      if (p.selectedTagIds.length + p.suggestedTags.length >= MAX_TAGS) return p;
      return { ...p, selectedTagIds: [...p.selectedTagIds, tagId] };
    });
  }

  function addSuggestedTag() {
    setError(null);
    const cleaned = newTagEn.trim();
    if (cleaned.length < 2) {
      setError("Keyword must be at least 2 characters.");
      return;
    }
    if (totalTags >= MAX_TAGS) {
      setError(`You can select or suggest up to ${MAX_TAGS} keywords in total.`);
      return;
    }
    const norm = cleaned.toLowerCase();
    const dupInSuggested = values.suggestedTags.some((t) => t.nameEn.trim().toLowerCase() === norm);
    const dupInCategory = suggestedCategoryTags.some(
      (t) => values.selectedTagIds.includes(t.id) && t.name_en.trim().toLowerCase() === norm,
    );
    if (dupInSuggested || dupInCategory) {
      setError("This keyword is already added.");
      return;
    }
    setValues((p) => ({
      ...p,
      suggestedTags: [
        ...p.suggestedTags,
        {
          nameEn: cleaned,
          nameTe: newTagTe.trim(),
          transliteration: newTagTranslit.trim(),
        },
      ],
    }));
    setNewTagEn("");
    setNewTagTe("");
    setNewTagTranslit("");
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    await onSave(values);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Step 3: Search Discoverability</CardTitle>
        <CardDescription>
          Help TownPulse match your business accurately across English, Telugu, and Telugu
          transliteration searches. Separate what you provide (Services), what you excel at
          (Specialties), and how customers search for you (Keywords).
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-6">
          {/* A. Services */}
          <div className="space-y-2.5 rounded-xl border border-slate-200 p-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Services Offered</h3>
                <p className="text-xs text-slate-600">
                  Examples: Home delivery, AC repair, Haircut, Dental consultation
                </p>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() =>
                  setValues((p) => ({
                    ...p,
                    services: [...p.services, { nameEn: "", nameTe: "", priceRupees: "" }],
                  }))
                }
              >
                <Plus className="mr-1 h-3.5 w-3.5" /> Add Service
              </Button>
            </div>
            {values.services.map((svc, idx) => (
              <div key={idx} className="grid gap-2 sm:grid-cols-12">
                <Input
                  value={svc.nameEn}
                  onChange={(e) =>
                    setValues((p) => ({
                      ...p,
                      services: p.services.map((s, i) =>
                        i === idx ? { ...s, nameEn: e.target.value } : s,
                      ),
                    }))
                  }
                  placeholder="Service name (English)"
                  className="h-9 text-xs sm:col-span-5"
                />
                <Input
                  value={svc.nameTe}
                  onChange={(e) =>
                    setValues((p) => ({
                      ...p,
                      services: p.services.map((s, i) =>
                        i === idx ? { ...s, nameTe: e.target.value } : s,
                      ),
                    }))
                  }
                  placeholder="తెలుగు పేరు (optional)"
                  className="h-9 text-xs sm:col-span-4"
                />
                <Input
                  type="number"
                  min={0}
                  value={svc.priceRupees}
                  onChange={(e) =>
                    setValues((p) => ({
                      ...p,
                      services: p.services.map((s, i) =>
                        i === idx ? { ...s, priceRupees: e.target.value } : s,
                      ),
                    }))
                  }
                  placeholder="₹ Price"
                  className="h-9 text-xs sm:col-span-2"
                />
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    setValues((p) => ({
                      ...p,
                      services: p.services.filter((_, i) => i !== idx),
                    }))
                  }
                  className="text-red-600 sm:col-span-1"
                  aria-label="Remove service"
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </div>
            ))}
          </div>

          {/* B. Specialties */}
          <div className="space-y-2.5 rounded-xl border border-slate-200 p-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                  <Sparkles className="h-4 w-4 text-amber-600" /> Specialties &amp; Signature Items
                </h3>
                <p className="text-xs text-slate-600">
                  Examples: Chicken biryani, Men&apos;s clothing, Bridal makeup, Pediatric dentistry
                </p>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() =>
                  setValues((p) => ({
                    ...p,
                    specialties: [...p.specialties, { nameEn: "", nameTe: "", priceRupees: "" }],
                  }))
                }
              >
                <Plus className="mr-1 h-3.5 w-3.5" /> Add Specialty
              </Button>
            </div>
            {values.specialties.map((sp, idx) => (
              <div key={idx} className="grid gap-2 sm:grid-cols-12">
                <Input
                  value={sp.nameEn}
                  onChange={(e) =>
                    setValues((p) => ({
                      ...p,
                      specialties: p.specialties.map((s, i) =>
                        i === idx ? { ...s, nameEn: e.target.value } : s,
                      ),
                    }))
                  }
                  placeholder="Specialty (English)"
                  className="h-9 text-xs sm:col-span-5"
                />
                <Input
                  value={sp.nameTe}
                  onChange={(e) =>
                    setValues((p) => ({
                      ...p,
                      specialties: p.specialties.map((s, i) =>
                        i === idx ? { ...s, nameTe: e.target.value } : s,
                      ),
                    }))
                  }
                  placeholder="తెలుగు (optional)"
                  className="h-9 text-xs sm:col-span-4"
                />
                <Input
                  type="number"
                  min={0}
                  value={sp.priceRupees}
                  onChange={(e) =>
                    setValues((p) => ({
                      ...p,
                      specialties: p.specialties.map((s, i) =>
                        i === idx ? { ...s, priceRupees: e.target.value } : s,
                      ),
                    }))
                  }
                  placeholder="₹ Price"
                  className="h-9 text-xs sm:col-span-2"
                />
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    setValues((p) => ({
                      ...p,
                      specialties: p.specialties.filter((_, i) => i !== idx),
                    }))
                  }
                  className="text-red-600 sm:col-span-1"
                  aria-label="Remove specialty"
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </div>
            ))}
          </div>

          {/* C. Search Keywords & Multilingual Tags */}
          <div className="space-y-3 rounded-xl border border-slate-200 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                  <TagIcon className="h-4 w-4 text-teal-600" /> Search Keywords &amp; Tags
                </h3>
                <p className="text-xs text-slate-600">
                  Pick from approved category tags or suggest new multilingual phrases (reviewed by
                  moderators).
                </p>
              </div>
              <span className="text-xs font-semibold text-slate-600">
                {totalTags}/{MAX_TAGS} used
              </span>
            </div>

            {suggestedCategoryTags.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {suggestedCategoryTags.map((tag) => {
                  const active = values.selectedTagIds.includes(tag.id);
                  return (
                    <button
                      key={tag.id}
                      type="button"
                      onClick={() => toggleTag(tag.id)}
                      className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                        active
                          ? "border-teal-600 bg-teal-600 text-white"
                          : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      {tag.name_en} {tag.name_te ? `· ${tag.name_te}` : ""}
                    </button>
                  );
                })}
              </div>
            )}

            {existingBusinessTags.some((t) => t.status === "pending") && (
              <div className="flex flex-wrap gap-2">
                {existingBusinessTags
                  .filter((t) => t.status === "pending")
                  .map((t) => (
                    <Badge key={t.tag_id} variant="outline" className="text-xs">
                      {t.name_en} (Pending approval)
                    </Badge>
                  ))}
              </div>
            )}

            <div className="grid gap-2 pt-1 sm:grid-cols-12">
              <Input
                value={newTagEn}
                onChange={(e) => setNewTagEn(e.target.value)}
                placeholder="Suggest keyword (e.g., Family restaurant)"
                className="h-9 text-xs sm:col-span-4"
              />
              <Input
                value={newTagTe}
                onChange={(e) => setNewTagTe(e.target.value)}
                placeholder="తెలుగు (e.g., బిర్యానీ)"
                className="h-9 text-xs sm:col-span-3"
              />
              <Input
                value={newTagTranslit}
                onChange={(e) => setNewTagTranslit(e.target.value)}
                placeholder="Transliteration (optional)"
                className="h-9 text-xs sm:col-span-3"
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={addSuggestedTag}
                className="h-9 sm:col-span-2"
              >
                <Plus className="mr-1 h-3.5 w-3.5" /> Add
              </Button>
            </div>

            {values.suggestedTags.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {values.suggestedTags.map((st, idx) => (
                  <span
                    key={idx}
                    className="inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-xs text-amber-900"
                  >
                    {st.nameEn}
                    {st.nameTe ? ` · ${st.nameTe}` : ""}
                    <button
                      type="button"
                      onClick={() =>
                        setValues((p) => ({
                          ...p,
                          suggestedTags: p.suggestedTags.filter((_, i) => i !== idx),
                        }))
                      }
                      className="text-amber-700 hover:text-red-600"
                      aria-label={`Remove ${st.nameEn}`}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          {error && <p className="text-sm font-medium text-red-600">{error}</p>}

          <div className="flex items-center justify-between pt-2">
            <Button type="button" variant="outline" onClick={onBack}>
              Back
            </Button>
            <Button type="submit" disabled={saving}>
              {saving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              Save &amp; Continue to Presence
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
