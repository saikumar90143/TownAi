"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Camera, FileSpreadsheet, Loader2, Plus, Sparkles, Trash2, Upload } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { type CatalogItemRecord, merchantFetch } from "@/features/merchant/api";

interface CatalogItemsManagerProps {
  businessId: string;
  itemType: "product" | "service";
  heading: string;
}

interface DraftMenuItem {
  key: string;
  name_en: string;
  name_te: string;
  price_inr: string;
  description_en: string;
}

interface ParseMenuResponse {
  items: Array<{
    name_en: string;
    name_te: string | null;
    price_inr: number | null;
    description_en: string | null;
  }>;
  source: string;
  raw_text_preview: string | null;
  warning: string | null;
}

export function CatalogItemsManager({ businessId, itemType, heading }: CatalogItemsManagerProps) {
  const [mode, setMode] = useState<"single" | "menu">("single");
  const [items, setItems] = useState<CatalogItemRecord[]>([]);

  // Single add form state
  const [nameEn, setNameEn] = useState("");
  const [nameTe, setNameTe] = useState("");
  const [priceInr, setPriceInr] = useState("");
  const [descriptionEn, setDescriptionEn] = useState("");

  // Scan / upload menu state
  const [menuFile, setMenuFile] = useState<File | null>(null);
  const [rawText, setRawText] = useState("");
  const [parsing, setParsing] = useState(false);
  const [savingBulk, setSavingBulk] = useState(false);
  const [parseSource, setParseSource] = useState<string | null>(null);
  const [ocrPreview, setOcrPreview] = useState<string | null>(null);
  const [parseWarning, setParseWarning] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<DraftMenuItem[]>([]);

  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await merchantFetch<CatalogItemRecord[]>(
        `/businesses/${businessId}/catalog-items?item_type=${itemType}`
      );
      setItems(data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load items.");
    }
  }, [businessId, itemType]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleAdd(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await merchantFetch<CatalogItemRecord>(`/businesses/${businessId}/catalog-items`, {
        method: "POST",
        body: JSON.stringify({
          item_type: itemType,
          name_en: nameEn,
          name_te: nameTe || null,
          description_en: descriptionEn || null,
          price_paise: priceInr ? Math.round(Number(priceInr) * 100) : null,
        }),
      });
      setNameEn("");
      setNameTe("");
      setPriceInr("");
      setDescriptionEn("");
      setStatusMsg(`Added ${itemType}.`);
      await load();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not add item.");
    }
  }

  async function handleExtractMenu(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    if (!menuFile && !rawText.trim()) {
      setErrorMsg("Upload a menu photo/CSV file or paste your menu text first.");
      return;
    }
    setParsing(true);
    try {
      const form = new FormData();
      if (menuFile) form.append("file", menuFile);
      if (rawText.trim()) form.append("raw_text", rawText.trim());

      const res = await merchantFetch<ParseMenuResponse>(
        `/businesses/${businessId}/catalog-items/parse-menu`,
        {
          method: "POST",
          body: form,
        }
      );

      const mapped: DraftMenuItem[] = res.items.map((item, idx) => ({
        key: `${Date.now()}-${idx}`,
        name_en: item.name_en,
        name_te: item.name_te ?? "",
        price_inr: item.price_inr !== null ? String(item.price_inr) : "",
        description_en: item.description_en ?? "",
      }));
      setDrafts(mapped);
      setParseSource(res.source);
      setOcrPreview(res.raw_text_preview ?? null);
      setParseWarning(res.warning ?? null);
      if (mapped.length === 0) {
        if (res.raw_text_preview?.trim()) {
          setRawText(res.raw_text_preview.trim());
          setErrorMsg(
            "OCR read text from the image (copied into the text box above) but could not match prices automatically. Clean up lines to 'Item Name - Price' and click Extract again."
          );
        } else {
          setErrorMsg(
            "No text could be read from that image. Try a brighter, straight-on photo, or paste lines like 'Chicken Biryani - 220'."
          );
        }
      } else {
        setStatusMsg(
          `Extracted ${mapped.length} item${mapped.length === 1 ? "" : "s"}. Review or edit below, then click Save All.`
        );
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not extract items from menu.");
    } finally {
      setParsing(false);
    }
  }

  function updateDraft(key: string, field: keyof Omit<DraftMenuItem, "key">, value: string) {
    setDrafts((prev) => prev.map((row) => (row.key === key ? { ...row, [field]: value } : row)));
  }

  function removeDraft(key: string) {
    setDrafts((prev) => prev.filter((row) => row.key !== key));
  }

  function addBlankDraft() {
    setDrafts((prev) => [
      ...prev,
      { key: `${Date.now()}-new`, name_en: "", name_te: "", price_inr: "", description_en: "" },
    ]);
  }

  async function handleSaveBulk() {
    setErrorMsg(null);
    setStatusMsg(null);
    const valid = drafts.filter((d) => d.name_en.trim().length >= 2);
    if (valid.length === 0) {
      setErrorMsg("Add at least one valid item name before saving.");
      return;
    }
    setSavingBulk(true);
    try {
      const payload = {
        items: valid.map((d, idx) => ({
          item_type: itemType,
          name_en: d.name_en.trim(),
          name_te: d.name_te.trim() || null,
          description_en: d.description_en.trim() || null,
          price_paise:
            d.price_inr.trim() !== "" && !Number.isNaN(Number(d.price_inr))
              ? Math.round(Number(d.price_inr) * 100)
              : null,
          sort_order: idx,
        })),
      };
      const created = await merchantFetch<CatalogItemRecord[]>(
        `/businesses/${businessId}/catalog-items/bulk`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        }
      );
      setDrafts([]);
      setMenuFile(null);
      setRawText("");
      setParseSource(null);
      setStatusMsg(`Saved ${created.length} ${heading.toLowerCase()} to your catalog.`);
      await load();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not save extracted items.");
    } finally {
      setSavingBulk(false);
    }
  }

  async function handleDelete(itemId: string) {
    setErrorMsg(null);
    try {
      await merchantFetch<void>(`/businesses/${businessId}/catalog-items/${itemId}`, {
        method: "DELETE",
      });
      await load();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not delete item.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold tracking-tight">{heading}</h1>
        <div className="inline-flex rounded-lg border border-border bg-muted/40 p-1">
          <button
            type="button"
            onClick={() => {
              setMode("single");
              setErrorMsg(null);
              setStatusMsg(null);
            }}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${
              mode === "single"
                ? "bg-background text-foreground shadow-xs"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            Add Single Item
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("menu");
              setErrorMsg(null);
              setStatusMsg(null);
            }}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${
              mode === "menu"
                ? "bg-background text-foreground shadow-xs"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            <Camera className="h-3.5 w-3.5" aria-hidden="true" />
            Scan / Upload Menu
          </button>
        </div>
      </div>

      {mode === "single" ? (
        <Card className="p-5">
          <form onSubmit={(e) => void handleAdd(e)} className="grid gap-3 sm:grid-cols-2">
            <Input
              required
              placeholder={`${heading.slice(0, -1)} name (English)`}
              value={nameEn}
              onChange={(e) => setNameEn(e.target.value)}
            />
            <Input
              placeholder="Name in Telugu (optional)"
              value={nameTe}
              onChange={(e) => setNameTe(e.target.value)}
            />
            <Input
              type="number"
              min="0"
              step="1"
              placeholder="Price in INR (optional)"
              value={priceInr}
              onChange={(e) => setPriceInr(e.target.value)}
            />
            <Input
              placeholder="Short description (optional)"
              value={descriptionEn}
              onChange={(e) => setDescriptionEn(e.target.value)}
            />
            <div className="sm:col-span-2">
              <Button type="submit">Add {itemType}</Button>
            </div>
          </form>
          {statusMsg ? <p className="mt-2 text-xs text-emerald-700">{statusMsg}</p> : null}
          {errorMsg ? <p className="mt-2 text-xs text-rose-600">{errorMsg}</p> : null}
        </Card>
      ) : (
        <Card className="space-y-5 p-5">
          <div className="space-y-1">
            <h2 className="flex items-center gap-2 text-base font-semibold text-foreground">
              <Sparkles className="h-4 w-4 text-primary" aria-hidden="true" />
              Scan Menu Photo or Upload Price List
            </h2>
            <p className="text-xs text-muted-foreground">
              Take a photo of your printed menu, upload a JPG/PNG/CSV/TXT file, or paste your item
              list below. You can review and edit every item &amp; price before saving.
            </p>
          </div>

          <form onSubmit={(e) => void handleExtractMenu(e)} className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-border bg-muted/20 p-4 text-center transition-colors hover:border-primary/50 hover:bg-muted/40">
                <div className="flex items-center gap-2 text-primary">
                  <Camera className="h-5 w-5" aria-hidden="true" />
                  <Upload className="h-5 w-5" aria-hidden="true" />
                </div>
                <span className="text-xs font-semibold text-foreground">
                  {menuFile ? menuFile.name : "Snap Menu Photo or Choose Image / CSV"}
                </span>
                <span className="text-[11px] text-muted-foreground">
                  JPG, PNG, WebP, CSV, or TXT (max 8 MB)
                </span>
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp,.csv,.txt"
                  capture="environment"
                  className="hidden"
                  onChange={(e) => setMenuFile(e.target.files?.[0] ?? null)}
                />
              </label>

              <div className="space-y-1.5">
                <label
                  htmlFor="paste-menu-text"
                  className="flex items-center gap-1.5 text-xs font-medium text-foreground"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  Or paste menu / price list text
                </label>
                <textarea
                  id="paste-menu-text"
                  rows={4}
                  value={rawText}
                  onChange={(e) => setRawText(e.target.value)}
                  placeholder={"Chicken Biryani - 220\nMutton Biryani ₹320\nVeg Fried Rice - 150\nMasala Dosa, 70, Served with chutney"}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button type="submit" disabled={parsing || (!menuFile && !rawText.trim())}>
                {parsing ? (
                  <>
                    <Loader2 className="mr-1.5 h-4 w-4 animate-spin" aria-hidden="true" />
                    Scanning menu...
                  </>
                ) : (
                  "Extract Items & Prices"
                )}
              </Button>
              {menuFile ? (
                <Button type="button" variant="ghost" size="sm" onClick={() => setMenuFile(null)}>
                  Clear file
                </Button>
              ) : null}
            </div>
          </form>

          {statusMsg ? <p className="text-xs text-emerald-700">{statusMsg}</p> : null}
          {parseWarning ? (
            <p className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">
              {parseWarning}
            </p>
          ) : null}
          {errorMsg ? <p className="text-xs text-rose-600">{errorMsg}</p> : null}
          {ocrPreview && drafts.length > 0 ? (
            <details className="rounded-lg border border-border bg-muted/20 p-2.5 text-xs">
              <summary className="cursor-pointer font-medium text-muted-foreground">
                View raw text detected from image
              </summary>
              <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap text-[11px] text-foreground">
                {ocrPreview}
              </pre>
            </details>
          ) : null}

          {drafts.length > 0 ? (
            <div className="space-y-3 border-t border-border pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-foreground">
                    Review Extracted Items ({drafts.length})
                  </h3>
                  {parseSource ? (
                    <p className="text-[11px] text-muted-foreground">
                      Extracted via {parseSource.replace("_", " ")}
                    </p>
                  ) : null}
                </div>
                <Button type="button" variant="outline" size="sm" onClick={addBlankDraft}>
                  <Plus className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
                  Add row
                </Button>
              </div>

              <div className="space-y-2">
                {drafts.map((row) => (
                  <div
                    key={row.key}
                    className="grid items-center gap-2 rounded-lg border border-border bg-muted/20 p-2.5 sm:grid-cols-[1.5fr_0.7fr_1.3fr_auto]"
                  >
                    <Input
                      placeholder="Item name"
                      value={row.name_en}
                      onChange={(e) => updateDraft(row.key, "name_en", e.target.value)}
                    />
                    <Input
                      type="number"
                      min="0"
                      step="1"
                      placeholder="Price ₹"
                      value={row.price_inr}
                      onChange={(e) => updateDraft(row.key, "price_inr", e.target.value)}
                    />
                    <Input
                      placeholder="Description (optional)"
                      value={row.description_en}
                      onChange={(e) => updateDraft(row.key, "description_en", e.target.value)}
                    />
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      aria-label="Remove row"
                      onClick={() => removeDraft(row.key)}
                    >
                      <Trash2 className="h-4 w-4 text-rose-600" />
                    </Button>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-2 pt-1">
                <Button
                  type="button"
                  disabled={savingBulk}
                  onClick={() => void handleSaveBulk()}
                >
                  {savingBulk ? (
                    <>
                      <Loader2 className="mr-1.5 h-4 w-4 animate-spin" aria-hidden="true" />
                      Saving...
                    </>
                  ) : (
                    `Save All (${drafts.filter((d) => d.name_en.trim().length >= 2).length} items)`
                  )}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setDrafts([]);
                    setParseSource(null);
                  }}
                >
                  Discard
                </Button>
              </div>
            </div>
          ) : null}
        </Card>
      )}

      <Card className="divide-y divide-border p-5">
        {items.length === 0 ? (
          <p className="text-sm text-muted-foreground">No {heading.toLowerCase()} added yet.</p>
        ) : (
          items.map((item) => (
            <div key={item.id} className="flex items-center justify-between gap-3 py-3">
              <div>
                <p className="text-sm font-semibold text-foreground">{item.name_en}</p>
                {item.name_te ? (
                  <p className="text-xs text-muted-foreground">{item.name_te}</p>
                ) : null}
                {item.description_en ? (
                  <p className="text-xs text-muted-foreground">{item.description_en}</p>
                ) : null}
              </div>
              <div className="flex items-center gap-3">
                {item.price_paise !== null ? (
                  <span className="text-sm font-semibold text-primary">
                    ₹{(item.price_paise / 100).toFixed(0)}
                  </span>
                ) : null}
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  aria-label={`Delete ${item.name_en}`}
                  onClick={() => void handleDelete(item.id)}
                >
                  <Trash2 className="h-4 w-4 text-rose-600" />
                </Button>
              </div>
            </div>
          ))
        )}
      </Card>
    </div>
  );
}
