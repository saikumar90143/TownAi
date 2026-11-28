import { describe, expect, it } from "vitest";

import robots from "@/app/robots";
import sitemap from "@/app/sitemap";
import { DEFAULT_TOWN_SLUG } from "@/features/discovery/demo-data";
import { buildBreadcrumbJsonLd, safeJsonLd } from "@/lib/seo";

describe("SEO sitemap, robots, and structured data", () => {
  it("generates multilingual canonical sitemap entries with hreflang alternates", () => {
    const entries = sitemap();
    expect(entries.length).toBeGreaterThan(20);

    const townEn = entries.find((e) => e.url.endsWith(`/en/${DEFAULT_TOWN_SLUG}`));
    expect(townEn).toBeDefined();
    expect(townEn?.alternates?.languages).toMatchObject({
      en: expect.stringMatching(new RegExp(`/en/${DEFAULT_TOWN_SLUG}$`)),
      te: expect.stringMatching(new RegExp(`/te/${DEFAULT_TOWN_SLUG}$`)),
    });

    // Must not expose admin, merchant, or parameterized search URLs in sitemap
    expect(entries.some((e) => e.url.includes("/admin") || e.url.includes("/merchant"))).toBe(
      false
    );
    expect(entries.some((e) => e.url.includes("?"))).toBe(false);
  });

  it("blocks private consoles and parameterized duplicate URLs in robots.txt", () => {
    const cfg = robots();
    const rules = Array.isArray(cfg.rules) ? cfg.rules : [cfg.rules];
    const disallow = rules[0]?.disallow;
    expect(disallow).toEqual(expect.arrayContaining(["/admin", "/merchant", "/api", "/*?*"]));
    expect(cfg.sitemap).toMatch(/\/sitemap\.xml$/);
  });

  it("builds valid BreadcrumbList JSON-LD with 1-indexed positions", () => {
    const ld = buildBreadcrumbJsonLd([
      { name: "Home", path: "/en/jangaon" },
      { name: "Healthcare", path: "/en/jangaon/categories/healthcare" },
    ]);
    expect(ld["@type"]).toBe("BreadcrumbList");
    expect(ld.itemListElement).toHaveLength(2);
    expect(ld.itemListElement[0]?.position).toBe(1);
    expect(ld.itemListElement[1]?.position).toBe(2);
  });

  it("escapes script breakout characters in JSON-LD to prevent XSS", () => {
    const serialized = safeJsonLd({ name: "</script><script>alert(1)</script>&test" });
    expect(serialized).not.toContain("<");
    expect(serialized).not.toContain(">");
    expect(serialized).toContain("\\u003c/script\\u003e");
  });
});
