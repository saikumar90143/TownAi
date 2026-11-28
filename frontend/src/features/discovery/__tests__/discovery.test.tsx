import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { EmptyState } from "@/components/ui/empty-state";
import { BusinessCard } from "@/features/discovery/components/BusinessCard";
import { DEMO_BUSINESSES, searchTownBusinesses } from "@/features/discovery/demo-data";
import { pickLocalized } from "@/lib/i18n";

describe("Discovery data & components", () => {
  it("isolates search results strictly by townSlug and supports Tenglish tags", () => {
    const alphaResults = searchTownBusinesses("sample-town-alpha", { q: "mandula" });
    expect(alphaResults).toHaveLength(1);
    expect(alphaResults[0]?.slug).toBe("demo-wellness-pharmacy");

    const betaResults = searchTownBusinesses("sample-town-beta", { q: "mandula" });
    expect(betaResults).toHaveLength(0);
  });

  it("filters by verified and openNow flags", () => {
    const verifiedOpen = searchTownBusinesses("sample-town-alpha", {
      verified: true,
      openNow: true,
    });
    expect(verifiedOpen.length).toBeGreaterThan(0);
    expect(verifiedOpen.every((b) => b.isVerified && b.isOpenNow)).toBe(true);
  });

  it("renders BusinessCard in English and Telugu with Demo badge", () => {
    const sample = DEMO_BUSINESSES[0]!;
    const { rerender } = render(
      <BusinessCard business={sample} locale="en" areaName="Station Road" />
    );
    expect(screen.getByText(sample.nameEn)).toBeInTheDocument();
    expect(screen.getByText("Demo")).toBeInTheDocument();

    rerender(<BusinessCard business={sample} locale="te" areaName="స్టేషన్ రోడ్" />);
    expect(screen.getByText(sample.nameTe)).toBeInTheDocument();
    expect(screen.getByText("నమూనా")).toBeInTheDocument();
  });

  it("falls back to English when Telugu text is empty", () => {
    expect(pickLocalized("English Label", "", "te")).toBe("English Label");
    expect(pickLocalized("English Label", "తెలుగు లేబుల్", "te")).toBe("తెలుగు లేబుల్");
  });

  it("renders EmptyState with accessible reset link", () => {
    render(
      <EmptyState
        title="No matching listings found"
        description="Try clearing filters."
        actionHref="/en/sample-town-alpha/search"
        actionLabel="Reset filters"
      />
    );
    expect(screen.getByRole("link", { name: "Reset filters" })).toHaveAttribute(
      "href",
      "/en/sample-town-alpha/search"
    );
  });
});
