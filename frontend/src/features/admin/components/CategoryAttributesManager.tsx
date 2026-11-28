"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Check, Plus, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  merchantFetch,
  type CategoryAttributeRef,
  type CategoryRef,
} from "@/features/merchant/api";

interface AdminCategoryRow extends CategoryRef {
  is_active: boolean;
  sort_order: number;
}

export function CategoryAttributesManager() {
  const [categories, setCategories] = useState<AdminCategoryRow[]>([]);
  const [categoryId, setCategoryId] = useState("");
  const [attributes, setAttributes] = useState<CategoryAttributeRef[]>([]);

  // New category form
  const [newCatNameEn, setNewCatNameEn] = useState("");
  const [newCatNameTe, setNewCatNameTe] = useState("");
  const [newCatParentId, setNewCatParentId] = useState("");

  const [key, setKey] = useState("");
  const [labelEn, setLabelEn] = useState("");
  const [labelTe, setLabelTe] = useState("");
  const [valueType, setValueType] = useState<"boolean" | "select" | "number" | "text">("boolean");
  const [optionsCsv, setOptionsCsv] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadCategories = useCallback(async () => {
    try {
      const list = await merchantFetch<AdminCategoryRow[]>("/admin/categories");
      setCategories(list);
      setCategoryId((prev) => prev || list.find((c) => c.is_active)?.id || list[0]?.id || "");
    } catch {
      const fallback = await merchantFetch<CategoryRef[]>("/categories").catch(() => []);
      const mapped = fallback.map((c) => ({ ...c, is_active: true, sort_order: 0 }));
      setCategories(mapped);
      setCategoryId((prev) => prev || mapped[0]?.id || "");
    }
  }, []);

  useEffect(() => {
    void loadCategories();
  }, [loadCategories]);

  async function handleCreateCategory(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const slug = newCatNameEn
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "");
    try {
      await merchantFetch("/admin/categories", {
        method: "POST",
        body: JSON.stringify({
          slug,
          name_en: newCatNameEn.trim(),
          name_te: newCatNameTe.trim() || null,
          parent_id: newCatParentId || null,
          sort_order: 50,
        }),
      });
      setNewCatNameEn("");
      setNewCatNameTe("");
      setNewCatParentId("");
      await loadCategories();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create category.");
    }
  }

  async function handleToggleCategory(catId: string, isActive: boolean) {
    setError(null);
    try {
      await merchantFetch(`/admin/categories/${catId}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: isActive }),
      });
      await loadCategories();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update category.");
    }
  }

  const loadAttrs = useCallback(async () => {
    if (!categoryId) return;
    try {
      const data = await merchantFetch<CategoryAttributeRef[]>(
        `/categories/${categoryId}/attributes`
      );
      setAttributes(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load attributes.");
    }
  }, [categoryId]);

  useEffect(() => {
    void loadAttrs();
  }, [loadAttrs]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (!categoryId) return;
    setError(null);
    try {
      const options =
        valueType === "select"
          ? optionsCsv
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean)
          : null;
      await merchantFetch(`/admin/categories/${categoryId}/attributes`, {
        method: "POST",
        body: JSON.stringify({
          key: key.trim(),
          label_en: labelEn.trim(),
          label_te: labelTe.trim() || null,
          value_type: valueType,
          options,
          is_filterable: true,
        }),
      });
      setKey("");
      setLabelEn("");
      setLabelTe("");
      setOptionsCsv("");
      await loadAttrs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create attribute.");
    }
  }

  async function handleDeactivate(attrId: string) {
    if (!categoryId) return;
    try {
      await merchantFetch(`/admin/categories/${categoryId}/attributes/${attrId}`, {
        method: "DELETE",
      });
      await loadAttrs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to deactivate attribute.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Categories &amp; Dynamic Attributes</h1>
        <p className="mt-1 text-sm text-slate-600">
          Configure category-specific onboarding fields and search filters without code changes.
        </p>
      </div>

      {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      {/* Pending Merchant Category Requests */}
      {categories.some((c) => !c.is_active) && (
        <Card className="border-amber-200 bg-amber-50/40">
          <CardHeader>
            <CardTitle className="text-base">Pending Merchant Category Requests</CardTitle>
            <CardDescription>
              Approve requested categories so they become selectable during onboarding and search.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="divide-y text-sm">
              {categories
                .filter((c) => !c.is_active)
                .map((c) => (
                  <li key={c.id} className="flex items-center justify-between py-2">
                    <div>
                      <span className="font-semibold text-slate-900">{c.name_en}</span>
                      {c.name_te && <span className="ml-2 text-slate-600">({c.name_te})</span>}
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      onClick={() => void handleToggleCategory(c.id, true)}
                    >
                      <Check className="mr-1 h-3.5 w-3.5" /> Approve &amp; Activate
                    </Button>
                  </li>
                ))}
            </ul>
          </CardContent>
        </Card>
      )}

      {/* Add New Category */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Add New Category or Subcategory</CardTitle>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => void handleCreateCategory(e)}
            className="grid gap-3 sm:grid-cols-4"
          >
            <Input
              value={newCatNameEn}
              onChange={(e) => setNewCatNameEn(e.target.value)}
              placeholder="Category name (English)"
              required
            />
            <Input
              value={newCatNameTe}
              onChange={(e) => setNewCatNameTe(e.target.value)}
              placeholder="Telugu name (optional)"
            />
            <select
              value={newCatParentId}
              onChange={(e) => setNewCatParentId(e.target.value)}
              className="h-10 rounded-md border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="">Top-level Category</option>
              {categories
                .filter((c) => c.is_active && !c.parent_id)
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    Subcategory of: {c.name_en}
                  </option>
                ))}
            </select>
            <Button type="submit">
              <Plus className="mr-1.5 h-4 w-4" /> Create Category
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Add Attribute to Category</CardTitle>
          <CardDescription>
            Examples: Dine-in (boolean), Home delivery (boolean), Seating capacity (number), Pricing
            model (select).
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleCreate(e)} className="grid gap-3 sm:grid-cols-3">
            <select
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value)}
              className="h-10 rounded-md border border-slate-300 bg-white px-3 text-sm"
            >
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name_en}
                </option>
              ))}
            </select>
            <Input
              value={key}
              onChange={(e) => setKey(e.target.value)}
              placeholder="Key (e.g., family_seating)"
              required
            />
            <select
              value={valueType}
              onChange={(e) => setValueType(e.target.value as typeof valueType)}
              className="h-10 rounded-md border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="boolean">Boolean (Yes/No)</option>
              <option value="select">Select (Options)</option>
              <option value="number">Number</option>
              <option value="text">Text</option>
            </select>
            <Input
              value={labelEn}
              onChange={(e) => setLabelEn(e.target.value)}
              placeholder="Label (English)"
              required
            />
            <Input
              value={labelTe}
              onChange={(e) => setLabelTe(e.target.value)}
              placeholder="Label (Telugu, optional)"
            />
            {valueType === "select" ? (
              <Input
                value={optionsCsv}
                onChange={(e) => setOptionsCsv(e.target.value)}
                placeholder="Options comma-separated"
                required
              />
            ) : (
              <Button type="submit">
                <Plus className="mr-1.5 h-4 w-4" /> Add Attribute
              </Button>
            )}
            {valueType === "select" && (
              <Button type="submit" className="sm:col-span-3">
                <Plus className="mr-1.5 h-4 w-4" /> Add Select Attribute
              </Button>
            )}
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Active Attributes ({attributes.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {attributes.length === 0 ? (
            <p className="py-4 text-center text-sm text-slate-500">
              No attributes configured for this category yet.
            </p>
          ) : (
            <ul className="divide-y text-sm">
              {attributes.map((a) => (
                <li key={a.id} className="flex items-center justify-between py-2.5">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-slate-900">{a.label_en}</span>
                    <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">{a.key}</code>
                    <Badge variant="outline">{a.value_type}</Badge>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    className="text-red-600"
                    onClick={() => void handleDeactivate(a.id)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
