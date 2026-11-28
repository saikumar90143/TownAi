import { env } from "@/lib/env";

export interface ApiEnvelope<T> {
  data: T;
  meta: { request_id: string | null };
}

export interface TownRef {
  id: string;
  slug: string;
  name_en: string;
  name_te?: string | null;
}

export interface AreaRef {
  id: string;
  town_id: string;
  slug: string;
  name_en: string;
  name_te?: string | null;
  pincode?: string | null;
}

export interface CategoryRef {
  id: string;
  parent_id?: string | null;
  slug: string;
  name_en: string;
  name_te?: string | null;
  icon_name?: string | null;
}

export interface CompletenessItem {
  key: string;
  label: string;
  completed: boolean;
}

export interface BusinessRecord {
  id: string;
  town_id: string;
  area_id: string | null;
  slug: string;
  name_en: string;
  name_te: string | null;
  short_description_en: string | null;
  short_description_te: string | null;
  address_line_en: string | null;
  address_line_te: string | null;
  landmark_en: string | null;
  landmark_te: string | null;
  status: "draft" | "pending_review" | "published" | "suspended" | "archived";
  primary_phone: string | null;
  secondary_phone: string | null;
  whatsapp_phone: string | null;
  email?: string | null;
  website_url: string | null;
  social_links: Record<string, string>;
  onboarding_step?: number;
  has_physical_premises?: boolean;
  price_range?: "budget" | "moderate" | "premium" | "luxury" | null;
  payment_methods?: string[];
  attributes?: Record<string, unknown>;
  location: { lat: number; lng: number } | null;
  category_ids: string[];
  primary_category_id?: string | null;
  secondary_category_ids?: string[];
  is_verified: boolean;
  completeness: { score: number; items: CompletenessItem[] };
}

export interface BusinessHourRecord {
  id?: string;
  day_of_week: number;
  open_time: string | null;
  close_time: string | null;
  is_closed: boolean;
  is_24_hours: boolean;
}

export interface CatalogItemRecord {
  id: string;
  item_type: "product" | "service" | "specialty";
  name_en: string;
  name_te: string | null;
  description_en: string | null;
  price_paise: number | null;
  is_available: boolean;
}

export interface MediaRecord {
  id: string;
  media_type: string;
  storage_key: string;
  storage_provider?: string;
  mime_type: string;
  size_bytes: number;
  width_px?: number | null;
  height_px?: number | null;
  is_private?: boolean;
  status: string;
  is_cover: boolean;
}

export interface ServiceAreaRecord {
  id: string;
  town_id: string;
  area_id: string | null;
  radius_km: number | null;
  notes: string | null;
}

export interface TagRef {
  id: string;
  slug: string;
  name_en: string;
  name_te: string | null;
  transliterations: string[];
  category_id: string | null;
  status: "approved" | "pending" | "rejected" | "inactive";
  is_active: boolean;
}

export interface BusinessTagRecord {
  tag_id: string;
  slug: string;
  name_en: string;
  name_te: string | null;
  transliterations: string[];
  status: "approved" | "pending" | "rejected";
}

export interface CategoryAttributeRef {
  id: string;
  category_id: string;
  key: string;
  label_en: string;
  label_te: string | null;
  value_type: "text" | "number" | "boolean" | "select";
  options: string[] | null;
  is_filterable: boolean;
  is_required: boolean;
  validation_rules: Record<string, unknown>;
  is_active: boolean;
  sort_order: number;
}

export interface OnboardingStateResponse {
  business: BusinessRecord;
  service_areas: ServiceAreaRecord[];
  tags: BusinessTagRecord[];
  services: CatalogItemRecord[];
  specialties: CatalogItemRecord[];
  products: CatalogItemRecord[];
  hours: BusinessHourRecord[];
  media: MediaRecord[];
  category_attributes: CategoryAttributeRef[];
}

export interface PlaceSearchResult {
  display_name: string;
  address_line: string | null;
  landmark: string | null;
  lat: number;
  lng: number;
  provider: string;
}

export interface PlaceSearchResponse {
  provider: string;
  fallback_manual: boolean;
  results: PlaceSearchResult[];
}

export interface ReverseGeocodeResponse {
  provider: string;
  fallback_manual: boolean;
  display_name: string | null;
  address_line: string | null;
  landmark: string | null;
  pincode: string | null;
  lat: number;
  lng: number;
}

export interface PointValidationResponse {
  valid: boolean;
  distance_km: number | null;
  max_radius_km: number | null;
  message: string;
}

export interface OfferRecord {
  id: string;
  title_en: string;
  title_te: string | null;
  description_en: string | null;
  status: string;
  starts_at: string;
  ends_at: string;
}

export interface EngagementSummary {
  profile_views: number;
  call_clicks: number;
  whatsapp_clicks: number;
  directions_clicks: number;
  share_clicks: number;
  offer_views: number;
}

export interface SubscriptionSummary {
  current_tier: string;
  status: string;
  payment_integration_enabled: boolean;
  ends_at: string | null;
  available_plans: Array<{
    code: string;
    name_en: string;
    duration_days: number;
    base_price_paise: number;
  }>;
}

export interface TeamOverview {
  members: Array<{
    membership_id: string;
    user_id: string;
    full_name: string | null;
    phone_e164: string | null;
    email: string | null;
    role: string;
    is_active: boolean;
  }>;
  invitations: Array<{
    id: string;
    invited_phone_e164: string | null;
    invited_email: string | null;
    role: string;
    status: string;
    expires_at: string;
  }>;
}

function getCsrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(/(?:^|;\s*)tp_csrf=([^;]+)/);
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

export async function merchantFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData) && init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getCsrfCookie();
    if (csrf) headers.set("X-CSRF-Token", csrf);
  }

  const res = await fetch(`${env.apiBaseUrl}${path}`, {
    ...init,
    method,
    headers,
    credentials: "include",
  });

  if (res.status === 204) return undefined as T;

  const json = (await res.json()) as ApiEnvelope<T> & {
    error?: { message?: string; details?: Array<{ field?: string; message?: string }> };
  };
  if (!res.ok) {
    const detailText = json.error?.details
      ?.map((d) => (d.field ? `${d.field}: ${d.message}` : d.message))
      .filter(Boolean)
      .join(" · ");
    throw new Error(detailText || json.error?.message || `Request failed (${res.status})`);
  }
  return json.data;
}
