"use client";

import { use, useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { merchantFetch } from "@/features/merchant/api";

interface PlanItem {
  id: string;
  code: string;
  name_en: string;
  duration_days: number;
  base_price_paise: number;
  currency_code: string;
  features: Record<string, unknown>;
}

interface Entitlements {
  plan_code: string;
  subscription_status: string;
  ends_at: string | null;
  max_photos: number;
  max_active_offers: number;
  sponsored_slots: number;
  analytics_access: boolean;
}

interface InvoiceItem {
  id: string;
  invoice_number: string;
  amount_paise: number;
  status: string;
  issued_at: string;
}

export default function SubscriptionPage({ params }: { params: Promise<{ businessId: string }> }) {
  const { businessId } = use(params);
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [entitlements, setEntitlements] = useState<Entitlements | null>(null);
  const [invoices, setInvoices] = useState<InvoiceItem[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [p, e, inv] = await Promise.all([
        merchantFetch<PlanItem[]>("/monetization/plans"),
        merchantFetch<Entitlements>(`/businesses/${businessId}/entitlements`),
        merchantFetch<InvoiceItem[]>(`/businesses/${businessId}/invoices`),
      ]);
      setPlans(p);
      setEntitlements(e);
      setInvoices(inv);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load subscription details.");
    }
  }, [businessId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleCheckout(planCode: string) {
    setMsg(null);
    setError(null);
    try {
      const res = await merchantFetch<{
        invoice_number: string;
        subscription_status: string;
        provider_order_id: string | null;
      }>(`/businesses/${businessId}/subscriptions/checkout`, {
        method: "POST",
        body: JSON.stringify({ plan_code: planCode }),
      });
      setMsg(
        res.subscription_status === "active"
          ? `Plan activated (${res.invoice_number}).`
          : `Checkout order ${res.provider_order_id ?? ""} created (${res.invoice_number}). Awaiting payment confirmation webhook.`
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Checkout failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Subscription & Plans</h1>
        <p className="text-sm text-muted-foreground">
          Compare configurable Free, Growth, and Premium plans. Paid plans activate only after
          server-verified payment confirmation.
        </p>
      </div>

      {msg ? <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{msg}</p> : null}
      {error ? <p className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</p> : null}

      {entitlements ? (
        <Card className="flex flex-wrap items-center justify-between gap-4 p-5">
          <div>
            <p className="text-xs text-muted-foreground">Active Plan</p>
            <p className="text-lg font-bold capitalize">{entitlements.plan_code}</p>
            <p className="text-xs text-muted-foreground">
              Photos: {entitlements.max_photos} · Active Offers: {entitlements.max_active_offers} ·
              Sponsored Slots: {entitlements.sponsored_slots}
            </p>
          </div>
          <Badge variant="verified">{entitlements.subscription_status}</Badge>
        </Card>
      ) : null}

      {/* Dynamic Plan Comparison — prices & features loaded strictly from backend DB */}
      <div className="grid gap-4 md:grid-cols-3">
        {plans.map((plan) => {
          const isCurrent = entitlements?.plan_code === plan.code;
          return (
            <Card key={plan.id} className="flex flex-col justify-between gap-4 p-5">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold">{plan.name_en}</h2>
                  {isCurrent ? <Badge variant="verified">Current</Badge> : null}
                </div>
                <p className="text-2xl font-bold text-primary">
                  ₹{(plan.base_price_paise / 100).toFixed(0)}{" "}
                  <span className="text-xs font-normal text-muted-foreground">
                    / {plan.duration_days}d
                  </span>
                </p>
                <ul className="space-y-1 text-xs text-muted-foreground">
                  {Object.entries(plan.features).map(([k, v]) => (
                    <li key={k}>
                      {k.replace(/_/g, " ")}:{" "}
                      <strong className="text-foreground">{String(v)}</strong>
                    </li>
                  ))}
                </ul>
              </div>
              <Button
                type="button"
                variant={isCurrent ? "outline" : "default"}
                disabled={isCurrent}
                onClick={() => void handleCheckout(plan.code)}
              >
                {isCurrent ? "Active Plan" : `Choose ${plan.name_en}`}
              </Button>
            </Card>
          );
        })}
      </div>

      {/* Invoices */}
      <Card className="divide-y divide-border p-5">
        <h2 className="pb-3 text-sm font-semibold">Invoices</h2>
        {invoices.length === 0 ? (
          <p className="pt-3 text-sm text-muted-foreground">No invoices yet.</p>
        ) : (
          invoices.map((inv) => (
            <div key={inv.id} className="flex items-center justify-between py-3 text-sm">
              <div>
                <p className="font-medium">{inv.invoice_number}</p>
                <p className="text-xs text-muted-foreground">
                  ₹{(inv.amount_paise / 100).toFixed(0)}
                </p>
              </div>
              <Badge variant={inv.status === "paid" ? "verified" : "demo"}>{inv.status}</Badge>
            </div>
          ))
        )}
      </Card>
    </div>
  );
}
