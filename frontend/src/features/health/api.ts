import { apiFetch } from "@/lib/api-client";

export interface LivenessPayload {
  status: string;
}

export async function fetchBackendLiveness(): Promise<LivenessPayload> {
  const envelope = await apiFetch<LivenessPayload>("/health/live", { cache: "no-store" });
  return envelope.data;
}
