"use client";

import { use, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { type BusinessRecord, merchantFetch } from "@/features/merchant/api";

export default function BusinessSettingsPage({
  params,
}: {
  params: Promise<{ businessId: string }>;
}) {
  const { businessId } = use(params);
  const [biz, setBiz] = useState<BusinessRecord | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    merchantFetch<BusinessRecord>(`/businesses/${businessId}`)
      .then(setBiz)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load settings."));
  }, [businessId]);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
      {error ? (
        <Card className="p-5 text-sm text-rose-600">{error}</Card>
      ) : biz ? (
        <Card className="space-y-4 p-5 text-sm">
          <div className="flex items-center justify-between border-b border-border pb-3">
            <span className="text-muted-foreground">Listing Slug</span>
            <code className="rounded bg-secondary px-2 py-0.5 text-xs">{biz.slug}</code>
          </div>
          <div className="flex items-center justify-between border-b border-border pb-3">
            <span className="text-muted-foreground">Publishing Status</span>
            <Badge variant={biz.status === "published" ? "verified" : "demo"}>
              {biz.status.replace("_", " ")}
            </Badge>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">Verification</span>
            <span>{biz.is_verified ? "Verified by Town Moderator" : "Pending moderation"}</span>
          </div>
        </Card>
      ) : (
        <Card className="p-5 text-sm text-muted-foreground">Loading settings...</Card>
      )}
    </div>
  );
}
