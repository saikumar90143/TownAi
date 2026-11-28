import type { MetadataRoute } from "next";

import { DEMO_BUSINESSES, DEMO_CATEGORIES, DEMO_TOWNS } from "@/features/discovery/demo-data";
import { SUPPORTED_LOCALES } from "@/lib/i18n";
import { absoluteUrl } from "@/lib/seo";

export default function sitemap(): MetadataRoute.Sitemap {
  const now = new Date();
  const entries: MetadataRoute.Sitemap = [];

  for (const town of DEMO_TOWNS) {
    // Town landing pages + directory index pages
    for (const suffix of ["", "/categories", "/offers"]) {
      for (const locale of SUPPORTED_LOCALES) {
        const path = `/${locale}/${town.slug}${suffix}`;
        entries.push({
          url: absoluteUrl(path),
          lastModified: now,
          changeFrequency: suffix === "/offers" ? "daily" : "weekly",
          priority: suffix === "" ? 1.0 : 0.8,
          alternates: {
            languages: {
              en: absoluteUrl(`/en/${town.slug}${suffix}`),
              te: absoluteUrl(`/te/${town.slug}${suffix}`),
            },
          },
        });
      }
    }

    // Category landing pages
    for (const cat of DEMO_CATEGORIES) {
      for (const locale of SUPPORTED_LOCALES) {
        entries.push({
          url: absoluteUrl(`/${locale}/${town.slug}/categories/${cat.slug}`),
          lastModified: now,
          changeFrequency: "weekly",
          priority: 0.7,
          alternates: {
            languages: {
              en: absoluteUrl(`/en/${town.slug}/categories/${cat.slug}`),
              te: absoluteUrl(`/te/${town.slug}/categories/${cat.slug}`),
            },
          },
        });
      }
    }

    // Business profile pages
    const townBusinesses = DEMO_BUSINESSES.filter((b) => b.townSlug === town.slug);
    for (const biz of townBusinesses) {
      const lastMod = new Date(now.getTime() - biz.addedDaysAgo * 86_400_000);
      for (const locale of SUPPORTED_LOCALES) {
        entries.push({
          url: absoluteUrl(`/${locale}/${town.slug}/b/${biz.slug}`),
          lastModified: lastMod,
          changeFrequency: "weekly",
          priority: 0.9,
          alternates: {
            languages: {
              en: absoluteUrl(`/en/${town.slug}/b/${biz.slug}`),
              te: absoluteUrl(`/te/${town.slug}/b/${biz.slug}`),
            },
          },
        });
      }
    }
  }

  return entries;
}
