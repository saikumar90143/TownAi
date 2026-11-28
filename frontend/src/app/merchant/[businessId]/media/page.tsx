"use client";

import { use, useCallback, useEffect, useState, type ChangeEvent } from "react";
import { Image as ImageIcon, Loader2, Trash2, Upload } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { resolvePublicMediaUrl } from "@/features/discovery/api";
import { type MediaRecord, merchantFetch } from "@/features/merchant/api";

const ALLOWED_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const MAX_BYTES = 5 * 1024 * 1024;

type UploadKind = "logo" | "cover" | "photo";

const UPLOAD_CARDS: Array<{ kind: UploadKind; title: string; subtitle: string }> = [
  {
    kind: "logo",
    title: "Upload Logo",
    subtitle: "Square brand icon shown on cards & profile",
  },
  {
    kind: "cover",
    title: "Upload Cover Photo",
    subtitle: "Wide banner image shown at the top of your profile",
  },
  {
    kind: "photo",
    title: "Upload Gallery Photo",
    subtitle: "Storefront, interior, dishes, or product photos",
  },
];

export default function MediaLibraryPage({ params }: { params: Promise<{ businessId: string }> }) {
  const { businessId } = use(params);
  const [items, setItems] = useState<MediaRecord[]>([]);
  const [uploadingKind, setUploadingKind] = useState<UploadKind | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setItems(await merchantFetch<MediaRecord[]>(`/businesses/${businessId}/media`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load media.");
    }
  }, [businessId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleFileChange(e: ChangeEvent<HTMLInputElement>, kind: UploadKind) {
    const file = e.target.files?.[0];
    if (!file) return;
    setMsg(null);
    setError(null);

    if (!ALLOWED_TYPES.has(file.type)) {
      setError("Only JPEG, PNG, and WebP images are allowed.");
      e.target.value = "";
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("Image must be 5 MB or smaller.");
      e.target.value = "";
      return;
    }

    setUploadingKind(kind);
    const formData = new FormData();
    formData.append("file", file);
    formData.append("media_type", kind);
    formData.append("is_cover", kind === "cover" ? "true" : "false");
    try {
      await merchantFetch<MediaRecord>(`/businesses/${businessId}/media`, {
        method: "POST",
        body: formData,
      });
      setMsg(
        kind === "logo"
          ? "Business logo uploaded."
          : kind === "cover"
            ? "Cover photo uploaded."
            : "Gallery photo uploaded."
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploadingKind(null);
      e.target.value = "";
    }
  }

  async function handleDelete(mediaId: string) {
    setError(null);
    setMsg(null);
    try {
      await merchantFetch<void>(`/businesses/${businessId}/media/${mediaId}`, {
        method: "DELETE",
      });
      setMsg("Media deleted.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete media.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Media Library</h1>
        <p className="text-sm text-muted-foreground">
          Upload your business logo, cover banner, and gallery photos (JPEG, PNG, WebP · max 5 MB).
        </p>
      </div>

      <Card className="space-y-4 p-5">
        <div className="grid gap-3 sm:grid-cols-3">
          {UPLOAD_CARDS.map((card) => (
            <label
              key={card.kind}
              className="flex cursor-pointer flex-col items-center justify-center gap-1.5 rounded-xl border border-dashed border-primary/40 bg-teal-50/30 p-4 text-center transition-colors hover:border-primary hover:bg-teal-50/70"
            >
              {uploadingKind === card.kind ? (
                <Loader2 className="h-5 w-5 animate-spin text-primary" aria-hidden="true" />
              ) : (
                <Upload className="h-5 w-5 text-primary" aria-hidden="true" />
              )}
              <span className="text-sm font-semibold text-foreground">{card.title}</span>
              <span className="text-[11px] text-muted-foreground">{card.subtitle}</span>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="sr-only"
                disabled={uploadingKind !== null}
                onChange={(e) => void handleFileChange(e, card.kind)}
              />
            </label>
          ))}
        </div>
        {msg ? <p className="text-xs font-medium text-emerald-700">{msg}</p> : null}
        {error ? <p className="text-xs font-medium text-rose-600">{error}</p> : null}
      </Card>

      <Card className="p-5">
        {items.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-6 text-center text-sm text-muted-foreground">
            <ImageIcon className="mb-2 h-7 w-7 text-slate-400" aria-hidden="true" />
            No logo, cover photo, or gallery images uploaded yet.
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {items.map((m) => {
              const previewUrl = resolvePublicMediaUrl(m.storage_key);
              return (
                <div
                  key={m.id}
                  className="overflow-hidden rounded-xl border border-border bg-background"
                >
                  {previewUrl ? (
                    <img
                      src={previewUrl}
                      alt={m.media_type}
                      className="h-36 w-full bg-slate-100 object-cover"
                    />
                  ) : null}
                  <div className="flex items-center justify-between gap-2 p-3">
                    <div className="min-w-0 space-y-1">
                      <Badge variant="outline" className="capitalize">
                        {m.media_type}
                      </Badge>
                      <p className="truncate text-xs text-muted-foreground">
                        {(m.size_bytes / 1024).toFixed(0)} KB
                        {m.width_px && m.height_px ? ` · ${m.width_px}×${m.height_px}` : ""}
                      </p>
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      aria-label={`Delete ${m.media_type}`}
                      onClick={() => void handleDelete(m.id)}
                    >
                      <Trash2 className="h-4 w-4 text-rose-600" />
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Card>
    </div>
  );
}
