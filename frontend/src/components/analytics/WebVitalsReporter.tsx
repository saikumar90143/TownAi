"use client";

import { useEffect } from "react";

import { env } from "@/lib/env";

function sendVital(metric: "LCP" | "INP" | "CLS", value: number) {
  if (typeof navigator === "undefined" || typeof navigator.sendBeacon !== "function") return;
  const payload = JSON.stringify({
    metric,
    value: Math.round(value * 1000) / 1000,
    path: window.location.pathname,
  });
  navigator.sendBeacon(
    `${env.apiBaseUrl}/analytics/web-vitals`,
    new Blob([payload], { type: "application/json" })
  );
}

export function WebVitalsReporter() {
  useEffect(() => {
    if (typeof PerformanceObserver === "undefined") return;
    let lcpValue = 0;
    let clsValue = 0;
    let maxInp = 0;
    const observers: PerformanceObserver[] = [];

    const observe = (type: string, cb: (entries: PerformanceEntryList) => void) => {
      try {
        const obs = new PerformanceObserver((list) => cb(list.getEntries()));
        obs.observe({ type, buffered: true });
        observers.push(obs);
      } catch {
        // Unsupported entryType in current browser
      }
    };

    observe("largest-contentful-paint", (entries) => {
      const last = entries[entries.length - 1];
      if (last) lcpValue = last.startTime;
    });
    observe("layout-shift", (entries) => {
      for (const entry of entries) {
        const shift = entry as PerformanceEntry & { value?: number; hadRecentInput?: boolean };
        if (!shift.hadRecentInput && typeof shift.value === "number") clsValue += shift.value;
      }
    });
    observe("event", (entries) => {
      for (const entry of entries) {
        if (entry.duration > maxInp) maxInp = entry.duration;
      }
    });

    const flush = () => {
      if (lcpValue > 0) sendVital("LCP", lcpValue);
      sendVital("CLS", clsValue);
      if (maxInp > 0) sendVital("INP", maxInp);
    };

    const onHide = () => {
      if (document.visibilityState === "hidden") flush();
    };
    document.addEventListener("visibilitychange", onHide, { once: true });
    return () => {
      document.removeEventListener("visibilitychange", onHide);
      for (const obs of observers) obs.disconnect();
    };
  }, []);

  return null;
}
