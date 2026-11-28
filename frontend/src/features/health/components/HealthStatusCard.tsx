"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { fetchBackendLiveness } from "@/features/health/api";

type HealthState = "loading" | "ok" | "unreachable";

export function HealthStatusCard() {
  const [status, setStatus] = useState<HealthState>("loading");

  const check = useCallback(async () => {
    setStatus("loading");
    try {
      const res = await fetchBackendLiveness();
      setStatus(res.status === "ok" ? "ok" : "unreachable");
    } catch {
      setStatus("unreachable");
    }
  }, []);

  useEffect(() => {
    void check();
  }, [check]);

  return (
    <section
      aria-label="Backend health status"
      className="rounded-lg border border-border bg-card p-5 shadow-xs"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <Activity className="h-5 w-5 text-primary" aria-hidden="true" />
          <div>
            <h2 className="text-sm font-semibold">FastAPI Backend Liveness</h2>
            <p className="text-xs text-muted-foreground" data-testid="health-status">
              {status === "loading" && "Checking backend health..."}
              {status === "ok" && "Connected — /api/v1/health/live returned ok"}
              {status === "unreachable" && "Backend unreachable — start FastAPI on port 8000"}
            </p>
          </div>
        </div>
        <Button variant="outline" size="sm" onClick={() => void check()}>
          <RefreshCw className="h-4 w-4" aria-hidden="true" />
          Recheck
        </Button>
      </div>
    </section>
  );
}
