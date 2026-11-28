import { env } from "@/lib/env";

export interface ApiEnvelope<T> {
  data: T;
  meta: {
    request_id: string | null;
  };
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<ApiEnvelope<T>> {
  const baseUrl = typeof window === "undefined" ? env.internalApiBaseUrl : env.apiBaseUrl;
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(typeof init?.body === "string" ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });

  if (!response.ok) {
    throw new Error(`API request failed with status ${response.status}`);
  }

  return (await response.json()) as ApiEnvelope<T>;
}
