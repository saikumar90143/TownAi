"use client";

import { use, useEffect, useState, type FormEvent } from "react";
import { Plus, Tag, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  type AreaRef,
  type BusinessRecord,
  type BusinessTagRecord,
  type CategoryRef,
  type OnboardingStateResponse,
  type TagRef,
  merchantFetch,
} from "@/features/merchant/api";

export default function BusinessProfileEditorPage({
  params,
}: {
  params: Promise<{ businessId: string }>;
}) {
  const { businessId } = use(params);
  const [biz, setBiz] = useState<BusinessRecord | null>(null);
  const [areas, setAreas] = useState<AreaRef[]>([]);
  const [categories, setCategories] = useState<CategoryRef[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [addingArea, setAddingArea] = useState(false);
  const [newAreaName, setNewAreaName] = useState("");
  const [newAreaPincode, setNewAreaPincode] = useState("");
  const [areaBusy, setAreaBusy] = useState(false);

  // Search Tags state
  const [businessTags, setBusinessTags] = useState<BusinessTagRecord[]>([]);
  const [categoryTags, setCategoryTags] = useState<TagRef[]>([]);
  const [selectedTagIds, setSelectedTagIds] = useState<string[]>([]);
  const [customTags, setCustomTags] = useState<Array<{ name_en: string; name_te: string }>>([]);
  const [newTagEn, setNewTagEn] = useState("");
  const [newTagTe, setNewTagTe] = useState("");
  const [tagsSaving, setTagsSaving] = useState(false);
  const [tagsMsg, setTagsMsg] = useState<string | null>(null);
  const [tagsError, setTagsError] = useState<string | null>(null);

  async function handleAddArea() {
    if (!biz || !newAreaName.trim()) return;
    setAreaBusy(true);
    setError(null);
    setMsg(null);
    try {
      const created = await merchantFetch<AreaRef>(`/towns/${biz.town_id}/areas`, {
        method: "POST",
        body: JSON.stringify({
          name_en: newAreaName.trim(),
          pincode: newAreaPincode.trim() || null,
        }),
      });
      setAreas((prev) =>
        prev.some((a) => a.id === created.id)
          ? prev
          : [...prev, created].sort((a, b) => a.name_en.localeCompare(b.name_en))
      );
      setBiz({ ...biz, area_id: created.id });
      setNewAreaName("");
      setNewAreaPincode("");
      setAddingArea(false);
      setMsg(`Area "${created.name_en}" added and selected. Click Save Changes to apply.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add area.");
    } finally {
      setAreaBusy(false);
    }
  }

  useEffect(() => {
    void Promise.all([
      merchantFetch<BusinessRecord>(`/businesses/${businessId}`),
      merchantFetch<CategoryRef[]>("/categories"),
      merchantFetch<OnboardingStateResponse>(`/businesses/${businessId}/onboarding`).catch(
        () => null
      ),
    ])
      .then(([b, cats, onboardingState]) => {
        setBiz(b);
        setCategories(cats);
        if (onboardingState) {
          setBusinessTags(onboardingState.tags);
          setSelectedTagIds(onboardingState.tags.map((t) => t.tag_id));
        }
        const primaryCatId = b.primary_category_id || b.category_ids[0];
        if (primaryCatId) {
          void merchantFetch<TagRef[]>(`/categories/${primaryCatId}/tags`)
            .then(setCategoryTags)
            .catch(() => setCategoryTags([]));
        }
        return merchantFetch<AreaRef[]>(`/towns/${b.town_id}/areas`).then(setAreas);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load profile."));
  }, [businessId]);

  function handleAddCustomTag() {
    const cleaned = newTagEn.trim();
    if (cleaned.length < 2) return;
    if (
      customTags.some((t) => t.name_en.toLowerCase() === cleaned.toLowerCase()) ||
      businessTags.some((t) => t.name_en.toLowerCase() === cleaned.toLowerCase())
    ) {
      setNewTagEn("");
      setNewTagTe("");
      return;
    }
    setCustomTags((prev) => [...prev, { name_en: cleaned, name_te: newTagTe.trim() }]);
    setNewTagEn("");
    setNewTagTe("");
  }

  async function handleSaveTags() {
    setTagsSaving(true);
    setTagsMsg(null);
    setTagsError(null);
    try {
      const updated = await merchantFetch<OnboardingStateResponse>(
        `/businesses/${businessId}/discoverability`,
        {
          method: "PATCH",
          body: JSON.stringify({
            tag_ids: selectedTagIds,
            suggested_tags: customTags.map((t) => ({
              name_en: t.name_en,
              name_te: t.name_te || null,
              transliterations: [],
            })),
          }),
        }
      );
      setBusinessTags(updated.tags);
      setSelectedTagIds(updated.tags.map((t) => t.tag_id));
      setCustomTags([]);
      setTagsMsg("Search tags saved.");
    } catch (err) {
      setTagsError(err instanceof Error ? err.message : "Failed to save tags.");
    } finally {
      setTagsSaving(false);
    }
  }

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    if (!biz) return;
    setMsg(null);
    setError(null);
    try {
      const updated = await merchantFetch<BusinessRecord>(`/businesses/${businessId}`, {
        method: "PATCH",
        body: JSON.stringify({
          area_id: biz.area_id,
          name_en: biz.name_en,
          name_te: biz.name_te,
          short_description_en: biz.short_description_en,
          short_description_te: biz.short_description_te,
          address_line_en: biz.address_line_en,
          landmark_en: biz.landmark_en,
          primary_phone: biz.primary_phone,
          whatsapp_phone: biz.whatsapp_phone,
          website_url: biz.website_url,
          social_links: biz.social_links,
          location: biz.location,
          category_ids: biz.category_ids,
        }),
      });
      setBiz(updated);
      setMsg("Business profile saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile.");
    }
  }

  if (!biz)
    return <Card className="p-6 text-sm text-muted-foreground">{error || "Loading..."}</Card>;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold tracking-tight">Business Profile</h1>
      <Card className="p-5">
        <form onSubmit={(e) => void handleSave(e)} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Input
              required
              placeholder="Name (English)"
              value={biz.name_en}
              onChange={(e) => setBiz({ ...biz, name_en: e.target.value })}
            />
            <Input
              placeholder="Name (Telugu)"
              value={biz.name_te ?? ""}
              onChange={(e) => setBiz({ ...biz, name_te: e.target.value })}
            />
            <Input
              placeholder="Address"
              value={biz.address_line_en ?? ""}
              onChange={(e) => setBiz({ ...biz, address_line_en: e.target.value })}
            />
            <Input
              placeholder="Landmark"
              value={biz.landmark_en ?? ""}
              onChange={(e) => setBiz({ ...biz, landmark_en: e.target.value })}
            />
            <div className="space-y-1.5">
              <div className="flex items-center gap-2">
                <select
                  aria-label="Area"
                  value={biz.area_id ?? ""}
                  onChange={(e) => setBiz({ ...biz, area_id: e.target.value || null })}
                  className="min-h-11 flex-1 rounded-lg border border-border bg-background px-3 text-sm"
                >
                  <option value="">Select area</option>
                  {areas.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name_en}
                    </option>
                  ))}
                </select>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setAddingArea((v) => !v)}
                >
                  {addingArea ? "Cancel" : "+ Add area"}
                </Button>
              </div>
              {addingArea ? (
                <div className="flex flex-wrap gap-2 rounded-lg border border-border bg-muted/40 p-2.5">
                  <Input
                    placeholder="Area / locality name (e.g. Station Road)"
                    value={newAreaName}
                    onChange={(e) => setNewAreaName(e.target.value)}
                    className="min-w-[180px] flex-1"
                  />
                  <Input
                    placeholder="Pincode (optional)"
                    value={newAreaPincode}
                    onChange={(e) => setNewAreaPincode(e.target.value)}
                    className="w-32"
                  />
                  <Button
                    type="button"
                    size="sm"
                    disabled={areaBusy || newAreaName.trim().length < 2}
                    onClick={() => void handleAddArea()}
                  >
                    {areaBusy ? "Adding..." : "Add"}
                  </Button>
                </div>
              ) : null}
            </div>
            <Input
              placeholder="Primary phone (+91...)"
              value={biz.primary_phone ?? ""}
              onChange={(e) => setBiz({ ...biz, primary_phone: e.target.value })}
            />
            <Input
              placeholder="WhatsApp (+91...)"
              value={biz.whatsapp_phone ?? ""}
              onChange={(e) => setBiz({ ...biz, whatsapp_phone: e.target.value })}
            />
            <Input
              placeholder="Website (https://...)"
              value={biz.website_url ?? ""}
              onChange={(e) => setBiz({ ...biz, website_url: e.target.value })}
            />
          </div>

          <div className="space-y-2">
            <p className="text-xs font-semibold text-muted-foreground">Categories</p>
            <div className="flex flex-wrap gap-2">
              {categories.map((cat) => {
                const active = biz.category_ids.includes(cat.id);
                return (
                  <Button
                    key={cat.id}
                    type="button"
                    size="sm"
                    variant={active ? "default" : "outline"}
                    onClick={() =>
                      setBiz({
                        ...biz,
                        category_ids: active
                          ? biz.category_ids.filter((id) => id !== cat.id)
                          : [...biz.category_ids, cat.id].slice(0, 5),
                      })
                    }
                  >
                    {cat.name_en}
                  </Button>
                );
              })}
            </div>
          </div>

          <Button type="submit">Save Changes</Button>
          {msg ? <p className="text-xs text-emerald-700">{msg}</p> : null}
          {error ? <p className="text-xs text-rose-600">{error}</p> : null}
        </form>
      </Card>

      <Card className="space-y-4 p-5">
        <div className="space-y-1">
          <h2 className="flex items-center gap-2 text-base font-semibold text-foreground">
            <Tag className="h-4 w-4 text-primary" aria-hidden="true" />
            Search Tags &amp; Keywords (max 10)
          </h2>
          <p className="text-xs text-muted-foreground">
            Add keywords customers search for (e.g. biryani, tiffin, home delivery, pure veg).
          </p>
        </div>

        {/* Active Business Tags */}
        {businessTags.length > 0 || customTags.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {businessTags
              .filter((t) => selectedTagIds.includes(t.tag_id))
              .map((t) => (
                <Badge key={t.tag_id} variant="outline" className="gap-1.5 py-1 pr-1.5 pl-2.5">
                  <span>{t.name_en}</span>
                  <span className="text-[10px] text-muted-foreground">({t.status})</span>
                  <button
                    type="button"
                    aria-label={`Remove ${t.name_en}`}
                    onClick={() =>
                      setSelectedTagIds((prev) => prev.filter((id) => id !== t.tag_id))
                    }
                    className="rounded-full p-0.5 hover:bg-muted"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </Badge>
              ))}
            {customTags.map((ct) => (
              <Badge key={ct.name_en} variant="demo" className="gap-1.5 py-1 pr-1.5 pl-2.5">
                <span>{ct.name_en}</span>
                <button
                  type="button"
                  aria-label={`Remove ${ct.name_en}`}
                  onClick={() =>
                    setCustomTags((prev) => prev.filter((item) => item.name_en !== ct.name_en))
                  }
                  className="rounded-full p-0.5 hover:bg-muted"
                >
                  <X className="h-3 w-3" />
                </button>
              </Badge>
            ))}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">No search tags added yet.</p>
        )}

        {/* Suggested Category Tags */}
        {categoryTags.length > 0 ? (
          <div className="space-y-1.5">
            <p className="text-xs font-medium text-muted-foreground">Suggested for your category</p>
            <div className="flex flex-wrap gap-1.5">
              {categoryTags.map((tag) => {
                const active = selectedTagIds.includes(tag.id);
                return (
                  <Button
                    key={tag.id}
                    type="button"
                    size="sm"
                    variant={active ? "default" : "outline"}
                    onClick={() =>
                      setSelectedTagIds((prev) =>
                        active ? prev.filter((id) => id !== tag.id) : [...prev, tag.id].slice(0, 10)
                      )
                    }
                  >
                    {tag.name_en}
                  </Button>
                );
              })}
            </div>
          </div>
        ) : null}

        {/* Add Custom Tag */}
        <div className="flex flex-wrap gap-2">
          <Input
            placeholder="Add keyword (e.g. chicken biryani)"
            value={newTagEn}
            onChange={(e) => setNewTagEn(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                handleAddCustomTag();
              }
            }}
            className="min-w-[200px] flex-1"
          />
          <Input
            placeholder="Telugu keyword (optional)"
            value={newTagTe}
            onChange={(e) => setNewTagTe(e.target.value)}
            className="w-48"
          />
          <Button
            type="button"
            variant="outline"
            onClick={handleAddCustomTag}
            disabled={newTagEn.trim().length < 2}
          >
            <Plus className="mr-1 h-4 w-4" aria-hidden="true" />
            Add tag
          </Button>
        </div>

        <div className="flex items-center gap-3">
          <Button type="button" disabled={tagsSaving} onClick={() => void handleSaveTags()}>
            {tagsSaving ? "Saving tags..." : "Save Tags"}
          </Button>
          {tagsMsg ? <p className="text-xs text-emerald-700">{tagsMsg}</p> : null}
          {tagsError ? <p className="text-xs text-rose-600">{tagsError}</p> : null}
        </div>
      </Card>
    </div>
  );
}
