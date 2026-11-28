"use client";

import { use, useCallback, useEffect, useState } from "react";
import { CheckCircle2, Circle, Send } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  type BusinessRecord,
  type EngagementSummary,
  merchantFetch,
} from "@/features/merchant/api";

export default function BusinessOverviewPage({
  params,
}: {
  params: Promise<{ businessId: string }>;
}) {
  const { businessId } = use(params);
  const [biz, setBiz] = useState<BusinessRecord | null>(null);
  const [engagement, setEngagement] = useState<EngagementSummary | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [b, eng] = await Promise.all([
        merchantFetch<BusinessRecord>(`/businesses/${businessId}`),
        merchantFetch<EngagementSummary>(`/businesses/${businessId}/engagement`),
      ]);
      setBiz(b);
      setEngagement(eng);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load business overview.");
    }
  }, [businessId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleSubmitForReview() {
    setError(null);
    setMsg(null);
    try {
      const updated = await merchantFetch<BusinessRecord>(`/businesses/${businessId}/submit`, {
        method: "POST",
      });
      setBiz(updated);
      setMsg("Submitted for moderator review. Your business will stay pending until approved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submission failed.");
    }
  }

  if (error && !biz) {
    return (
      <Card className="p-6 text-sm text-rose-600" role="alert">
        {error}
      </Card>
    );
  }
  if (!biz) return <Card className="p-6 text-sm text-muted-foreground">Loading overview...</Card>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight">{biz.name_en}</h1>
            <Badge variant={biz.status === "published" ? "verified" : "demo"}>
              {biz.status.replace("_", " ")}
            </Badge>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            {biz.status === "draft" &&
              "Draft — complete your profile and submit for moderator approval."}
            {biz.status === "pending_review" &&
              "Pending moderator review — not publicly listed yet."}
            {biz.status === "published" && "Approved and live in town discovery."}
          </p>
        </div>

        {biz.status === "draft" ? (
          <Button type="button" onClick={() => void handleSubmitForReview()}>
            <Send className="h-4 w-4" aria-hidden="true" />
            Submit for Review
          </Button>
        ) : null}
      </div>

      {msg ? <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{msg}</p> : null}
      {error ? <p className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</p> : null}

      {/* Profile Completeness */}
      <Card className="space-y-4 p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Profile Completeness</h2>
          <span className="text-lg font-bold text-primary">{biz.completeness.score}%</span>
        </div>
        <div className="h-2.5 w-full overflow-hidden rounded-full bg-secondary">
          <div
            className="h-full rounded-full bg-primary transition-all"
            style={{ width: `${biz.completeness.score}%` }}
          />
        </div>
        <ul className="grid gap-2 sm:grid-cols-2">
          {biz.completeness.items.map((item) => (
            <li key={item.key} className="flex items-center gap-2 text-sm">
              {item.completed ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
              ) : (
                <Circle className="h-4 w-4 text-slate-300" aria-hidden="true" />
              )}
              <span className={item.completed ? "text-foreground" : "text-muted-foreground"}>
                {item.label}
              </span>
            </li>
          ))}
        </ul>
      </Card>

      {/* Quick Engagement Metrics */}
      {engagement ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { label: "Profile views", value: engagement.profile_views },
            { label: "Call taps", value: engagement.call_clicks },
            { label: "WhatsApp taps", value: engagement.whatsapp_clicks },
            { label: "Directions taps", value: engagement.directions_clicks },
          ].map((stat) => (
            <Card key={stat.label} className="p-4">
              <p className="text-xs text-muted-foreground">{stat.label}</p>
              <p className="mt-1 text-2xl font-bold text-foreground">{stat.value}</p>
            </Card>
          ))}
        </div>
      ) : null}
    </div>
  );
}
