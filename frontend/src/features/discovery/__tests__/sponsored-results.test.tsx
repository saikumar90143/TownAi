import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SponsoredResultsSection } from "@/features/discovery/components/SponsoredResultsSection";

describe("SponsoredResultsSection", () => {
  it("renders nothing when there are no active sponsored placements (never fabricates slots)", () => {
    const { container } = render(
      <SponsoredResultsSection items={[]} locale="en" townSlug="jangaon" />,
    );
    expect(container.firstChild).toBeNull();
  });

  it("renders Sponsored Results with visible Sponsored label and placement position", () => {
    render(
      <SponsoredResultsSection
        locale="en"
        townSlug="jangaon"
        items={[
          {
            id: "b1",
            slug: "spice-house",
            name_en: "Spice House",
            name_te: null,
            short_description_en: "Family dining restaurant",
            short_description_te: null,
            landmark_en: "Near Bus Stand",
            landmark_te: null,
            area_id: null,
            primary_phone: "+919876543210",
            whatsapp_phone: "+919876543210",
            website_url: "https://spicehouse.example",
            price_range: "moderate",
            is_verified: true,
            is_open_now: true,
            completeness_score: 90,
            freshness_status: "fresh",
            distance_meters: null,
            relevance_score: null,
            is_sponsored: true,
            sponsored_label: "Sponsored",
            placement_position: 1,
            campaign_id: "c1",
            placement_id: "p1",
            updated_at: new Date().toISOString(),
          },
        ]}
      />,
    );

    expect(screen.getByText("Sponsored Results")).toBeInTheDocument();
    expect(screen.getByText("Sponsored")).toBeInTheDocument();
    expect(screen.getByText("#1")).toBeInTheDocument();
    expect(screen.getByText("Spice House")).toBeInTheDocument();
    expect(screen.getByText("1 of 5 category placements active")).toBeInTheDocument();
  });
});
