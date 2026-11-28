"use client";

import { use, useCallback, useEffect, useState, type FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { merchantFetch, type OfferRecord } from "@/features/merchant/api";

export default function BusinessOffersPage({
  params,
}: {
  params: Promise<{ businessId: string }>;
}) {
  const { businessId } = use(params);
  const [offers, setOffers] = useState<OfferRecord[]>([]);
  const [titleEn, setTitleEn] = useState("");
  const [descEn, setDescEn] = useState("");
  const [daysValid, setDaysValid] = useState("14");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setOffers(await merchantFetch<OfferRecord[]>(`/businesses/${businessId}/offers`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load offers.");
    }
  }, [businessId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const now = new Date();
    const end = new Date(now.getTime() + Number(daysValid || 7) * 86400 * 1000);
    try {
      await merchantFetch<OfferRecord>(`/businesses/${businessId}/offers`, {
        method: "POST",
        body: JSON.stringify({
          title_en: titleEn,
          description_en: descEn || null,
          starts_at: now.toISOString(),
          ends_at: end.toISOString(),
        }),
      });
      setTitleEn("");
      setDescEn("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create offer.");
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold tracking-tight">Offers</h1>
      <Card className="p-5">
        <form onSubmit={(e) => void handleCreate(e)} className="grid gap-3 sm:grid-cols-2">
          <Input
            required
            placeholder="Offer title (English)"
            value={titleEn}
            onChange={(e) => setTitleEn(e.target.value)}
          />
          <Input
            type="number"
            min="1"
            max="90"
            placeholder="Duration in days"
            value={daysValid}
            onChange={(e) => setDaysValid(e.target.value)}
          />
          <Input
            className="sm:col-span-2"
            placeholder="Offer details (optional)"
            value={descEn}
            onChange={(e) => setDescEn(e.target.value)}
          />
          <div>
            <Button type="submit">Create Offer</Button>
          </div>
        </form>
        {error ? <p className="mt-2 text-xs text-rose-600">{error}</p> : null}
      </Card>

      <Card className="divide-y divide-border p-5">
        {offers.length === 0 ? (
          <p className="text-sm text-muted-foreground">No offers created yet.</p>
        ) : (
          offers.map((o) => (
            <div key={o.id} className="flex items-center justify-between gap-3 py-3">
              <div>
                <p className="text-sm font-semibold">{o.title_en}</p>
                {o.description_en ? (
                  <p className="text-xs text-muted-foreground">{o.description_en}</p>
                ) : null}
              </div>
              <Badge variant="verified">{o.status}</Badge>
            </div>
          ))
        )}
      </Card>
    </div>
  );
}
