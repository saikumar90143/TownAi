"use client";

import { use, useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { type BusinessHourRecord, merchantFetch } from "@/features/merchant/api";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

function defaultWeek(): BusinessHourRecord[] {
  return DAYS.map((_, idx) => ({
    day_of_week: idx,
    open_time: "09:00:00",
    close_time: "21:00:00",
    is_closed: false,
    is_24_hours: false,
  }));
}

export default function OpeningHoursPage({ params }: { params: Promise<{ businessId: string }> }) {
  const { businessId } = use(params);
  const [hours, setHours] = useState<BusinessHourRecord[]>(defaultWeek);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    merchantFetch<BusinessHourRecord[]>(`/businesses/${businessId}/hours`)
      .then((rows) => {
        if (rows.length > 0) setHours(rows);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load hours."));
  }, [businessId]);

  function updateRow(day: number, patch: Partial<BusinessHourRecord>) {
    setHours((prev) => prev.map((row) => (row.day_of_week === day ? { ...row, ...patch } : row)));
  }

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setMsg(null);
    setError(null);
    try {
      const saved = await merchantFetch<BusinessHourRecord[]>(`/businesses/${businessId}/hours`, {
        method: "PUT",
        body: JSON.stringify({ hours }),
      });
      setHours(saved);
      setMsg("Opening hours updated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save hours.");
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold tracking-tight">Opening Hours</h1>
      <Card className="p-5">
        <form onSubmit={(e) => void handleSave(e)} className="space-y-3">
          {hours.map((row) => (
            <div
              key={row.day_of_week}
              className="grid items-center gap-2 border-b border-border pb-3 sm:grid-cols-[120px_1fr_1fr_auto]"
            >
              <span className="text-sm font-medium">{DAYS[row.day_of_week]}</span>
              <input
                type="time"
                disabled={row.is_closed || row.is_24_hours}
                value={(row.open_time ?? "09:00").slice(0, 5)}
                onChange={(e) => updateRow(row.day_of_week, { open_time: `${e.target.value}:00` })}
                className="min-h-10 rounded-lg border border-border px-2.5 text-sm"
              />
              <input
                type="time"
                disabled={row.is_closed || row.is_24_hours}
                value={(row.close_time ?? "21:00").slice(0, 5)}
                onChange={(e) => updateRow(row.day_of_week, { close_time: `${e.target.value}:00` })}
                className="min-h-10 rounded-lg border border-border px-2.5 text-sm"
              />
              <label className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
                <input
                  type="checkbox"
                  checked={row.is_closed}
                  onChange={(e) => updateRow(row.day_of_week, { is_closed: e.target.checked })}
                />
                Closed
              </label>
            </div>
          ))}
          <Button type="submit">Save Hours</Button>
          {msg ? <p className="text-xs text-emerald-700">{msg}</p> : null}
          {error ? <p className="text-xs text-rose-600">{error}</p> : null}
        </form>
      </Card>
    </div>
  );
}
