import { apiFetch } from "@/lib/api-client";
import { env } from "@/lib/env";
import {
  getTownBySlug,
  type DemoArea,
  type DemoBusiness,
  type DemoCategory,
} from "@/features/discovery/demo-data";

export function resolvePublicMediaUrl(pathOrKey: string | null | undefined): string | null {
  if (!pathOrKey) return null;
  if (/^https?:\/\//i.test(pathOrKey)) return pathOrKey;
  let origin = "http://localhost:8000";
  try {
    origin = new URL(env.apiBaseUrl).origin;
  } catch {
    origin = "http://localhost:8000";
  }
  const normalized = pathOrKey.startsWith("/uploads/")
    ? pathOrKey
    : `/uploads/${pathOrKey.replace(/^\/+/, "")}`;
  return `${origin}${normalized}`;
}

export interface LiveArea {
  id: string;
  town_id: string;
  slug: string;
  name_en: string;
  name_te: string | null;
  pincode: string | null;
}

export interface LiveTown {
  id: string;
  slug: string;
  name_en: string;
  name_te: string | null;
}

export interface ResolvedTown {
  slug: string;
  nameEn: string;
  nameTe: string;
  isLive: boolean;
  id?: string;
}

export interface LiveCategoryNode {
  id: string;
  slug: string;
  name_en: string;
  name_te: string | null;
  icon_name: string | null;
  business_count: number;
  children: LiveCategoryNode[];
}

export interface LiveBusinessProfile {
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
  primary_phone: string | null;
  whatsapp_phone: string | null;
  website_url: string | null;
  social_links: Record<string, string>;
  price_range: string | null;
  payment_methods: string[];
  attributes: Record<string, unknown>;
  is_verified: boolean;
  completeness_score: number;
  categories: Array<{
    id: string;
    slug: string;
    name_en: string;
    name_te: string | null;
    is_primary: boolean;
  }>;
  catalog_items: Array<{
    id: string;
    item_type: string;
    name_en: string;
    name_te: string | null;
    description_en: string | null;
    price_paise: number | null;
  }>;
  hours: Array<{
    day_of_week: number;
    open_time: string | null;
    close_time: string | null;
    is_closed: boolean;
    is_24_hours: boolean;
  }>;
  tags: Array<{ slug: string; name_en: string; name_te: string | null }>;
  media?: Array<{ id: string; media_type: string; storage_key: string; is_cover: boolean }>;
  offers: Array<{
    id: string;
    title_en: string;
    title_te: string | null;
    description_en: string | null;
    ends_at: string;
  }>;
}

export async function fetchLiveTowns(): Promise<LiveTown[]> {
  try {
    const res = await apiFetch<LiveTown[]>("/towns", { cache: "no-store" });
    return res.data;
  } catch {
    return [];
  }
}

export async function resolveTown(townSlug: string): Promise<ResolvedTown | null> {
  const liveTowns = await fetchLiveTowns();
  const live = liveTowns.find((t) => t.slug === townSlug);
  if (live) {
    return {
      id: live.id,
      slug: live.slug,
      nameEn: live.name_en,
      nameTe: live.name_te ?? live.name_en,
      isLive: true,
    };
  }
  const demo = getTownBySlug(townSlug);
  if (demo) {
    return {
      slug: demo.slug,
      nameEn: demo.nameEn,
      nameTe: demo.nameTe,
      isLive: false,
    };
  }
  return null;
}

export async function fetchLiveTownAreas(townId: string): Promise<LiveArea[]> {
  try {
    const res = await apiFetch<LiveArea[]>(`/towns/${encodeURIComponent(townId)}/areas`, {
      cache: "no-store",
    });
    return res.data;
  } catch {
    return [];
  }
}

export function liveAreaToDemoArea(a: LiveArea, townSlug: string): DemoArea {
  return {
    slug: a.slug,
    townSlug,
    nameEn: a.name_en,
    nameTe: a.name_te ?? a.name_en,
    pincode: a.pincode ?? "",
  };
}

export async function fetchLiveCategoryTree(townSlug: string): Promise<LiveCategoryNode[]> {
  try {
    const res = await apiFetch<LiveCategoryNode[]>(
      `/towns/${encodeURIComponent(townSlug)}/categories/tree`,
      { cache: "no-store" }
    );
    return res.data;
  } catch {
    return [];
  }
}

export async function fetchLiveBusinessProfile(
  townSlug: string,
  businessSlug: string
): Promise<LiveBusinessProfile | null> {
  try {
    const res = await apiFetch<LiveBusinessProfile>(
      `/towns/${encodeURIComponent(townSlug)}/businesses/${encodeURIComponent(businessSlug)}`,
      { cache: "no-store" }
    );
    return res.data;
  } catch {
    return null;
  }
}

export function liveCategoryToDemoCategory(c: LiveCategoryNode): DemoCategory {
  const validIcons = new Set<DemoCategory["icon"]>([
    "heart-pulse",
    "utensils",
    "shopping-bag",
    "wrench",
    "graduation-cap",
    "pill",
  ]);
  const icon: DemoCategory["icon"] =
    c.icon_name && validIcons.has(c.icon_name as DemoCategory["icon"])
      ? (c.icon_name as DemoCategory["icon"])
      : "shopping-bag";
  return {
    slug: c.slug,
    nameEn: c.name_en,
    nameTe: c.name_te ?? c.name_en,
    icon,
  };
}

export function liveResultToCardBusiness(
  item: LiveSearchResultItem,
  townSlug: string,
  areaSlugById?: Record<string, string>
): DemoBusiness {
  return {
    slug: item.slug,
    townSlug,
    areaSlug: (item.area_id && areaSlugById?.[item.area_id]) || "",
    categorySlug: "",
    nameEn: item.name_en,
    nameTe: item.name_te ?? item.name_en,
    shortDescriptionEn: item.short_description_en ?? "",
    shortDescriptionTe: item.short_description_te ?? item.short_description_en ?? "",
    addressEn: item.landmark_en ?? "",
    addressTe: item.landmark_te ?? item.landmark_en ?? "",
    landmarkEn: item.landmark_en ?? "",
    landmarkTe: item.landmark_te ?? item.landmark_en ?? "",
    phone: item.primary_phone ?? "",
    whatsapp: (item.whatsapp_phone ?? item.primary_phone ?? "").replace(/\D/g, ""),
    location: { lat: 17.7265, lng: 79.152 },
    isVerified: item.is_verified,
    isOpenNow: item.is_open_now ?? true,
    isPopular: item.is_verified,
    addedDaysAgo: 0,
    tags: [],
    hours: [],
    services: [],
    logoUrl: resolvePublicMediaUrl(item.logo_url),
    coverUrl: resolvePublicMediaUrl(item.cover_url),
    isLive: true,
  };
}

export interface LiveSearchResultItem {
  id: string;
  slug: string;
  name_en: string;
  name_te: string | null;
  short_description_en: string | null;
  short_description_te: string | null;
  landmark_en: string | null;
  landmark_te: string | null;
  area_id: string | null;
  primary_phone: string | null;
  whatsapp_phone: string | null;
  website_url: string | null;
  price_range: string | null;
  logo_url?: string | null;
  cover_url?: string | null;
  is_verified: boolean;
  is_open_now: boolean | null;
  completeness_score: number;
  freshness_status: "fresh" | "aging" | "stale";
  distance_meters: number | null;
  relevance_score: number | null;
  is_sponsored: boolean;
  sponsored_label: string | null;
  placement_position: number | null;
  campaign_id: string | null;
  placement_id: string | null;
  updated_at: string;
}

export interface LiveSearchResponse {
  sponsored_results: LiveSearchResultItem[];
  organic_results: LiveSearchResultItem[];
  pagination: {
    page: number;
    page_size: number;
    total_items: number;
    total_pages: number;
    has_next: boolean;
  };
  search_metadata?: {
    town_slug: string;
    resolved_category_id: string | null;
    resolved_subcategory_id: string | null;
    sponsored_count: number;
    query_language: string;
  };
}

export async function searchTownLive(
  townSlug: string,
  params: {
    q?: string;
    category?: string;
    area?: string;
    verified?: boolean;
    openNow?: boolean;
    sort?: string;
    page?: number;
    pageSize?: number;
  }
): Promise<LiveSearchResponse | null> {
  const qs = new URLSearchParams();
  if (params.q?.trim()) qs.set("q", params.q.trim());
  if (params.category?.trim()) qs.set("category", params.category.trim());
  if (params.area?.trim()) qs.set("area", params.area.trim());
  if (params.verified) qs.set("verified_only", "true");
  if (params.openNow) qs.set("open_now", "true");
  if (params.sort === "newest") qs.set("sort", "newest");
  if (params.page) qs.set("page", String(params.page));
  if (params.pageSize) qs.set("page_size", String(params.pageSize));

  try {
    const res = await apiFetch<LiveSearchResponse>(
      `/towns/${encodeURIComponent(townSlug)}/search?${qs.toString()}`,
      { cache: "no-store" }
    );
    return res.data;
  } catch {
    return null;
  }
}

export interface LiveAISearchResponse {
  detected_language: string;
  fallback_used: boolean;
  clarification_question: string | null;
  ai_summary: string | null;
  intent: {
    keywords: string | null;
    category_slug: string | null;
    area_or_landmark: string | null;
    max_price_rupees: number | null;
  };
  results: LiveSearchResponse;
}

export async function searchTownAI(
  townSlug: string,
  params: {
    query: string;
    page?: number;
    pageSize?: number;
  }
): Promise<LiveAISearchResponse | null> {
  try {
    const res = await apiFetch<LiveAISearchResponse>(
      `/towns/${encodeURIComponent(townSlug)}/search/ai`,
      {
        method: "POST",
        body: JSON.stringify({
          query: params.query.trim(),
          page: params.page ?? 1,
          page_size: params.pageSize ?? 12,
        }),
        cache: "no-store",
      }
    );
    return res.data;
  } catch {
    return null;
  }
}
