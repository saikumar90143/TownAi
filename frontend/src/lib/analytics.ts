import { env } from "@/lib/env";

export type TrackableEventType =
  | "search_impression"
  | "sponsored_impression"
  | "sponsored_click"
  | "profile_view"
  | "call_click"
  | "whatsapp_click"
  | "website_click"
  | "directions_click"
  | "share_click"
  | "offer_view"
  | "offer_click";

export interface AnalyticsEventPayload {
  business_id: string;
  event_type: TrackableEventType;
  locale?: string;
  campaign_id?: string | null;
  placement_id?: string | null;
  metadata?: Record<string, string | number | boolean>;
}

export function trackAnalyticsEvents(events: AnalyticsEventPayload[]): void {
  if (typeof window === "undefined" || events.length === 0) return;
  const body = JSON.stringify({
    events: events.slice(0, 25).map((e) => ({
      business_id: e.business_id,
      event_type: e.event_type,
      locale: e.locale ?? "en",
      campaign_id: e.campaign_id ?? null,
      placement_id: e.placement_id ?? null,
      metadata: e.metadata ?? {},
    })),
  });
  const url = `${env.apiBaseUrl}/analytics/events`;
  if (typeof navigator !== "undefined" && typeof navigator.sendBeacon === "function") {
    navigator.sendBeacon(url, new Blob([body], { type: "application/json" }));
    return;
  }
  void fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body,
    keepalive: true,
  }).catch(() => {});
}

export function trackAnalyticsEvent(event: AnalyticsEventPayload): void {
  trackAnalyticsEvents([event]);
}
