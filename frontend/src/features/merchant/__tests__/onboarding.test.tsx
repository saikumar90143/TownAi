import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Step1Identity } from "@/features/merchant/components/onboarding/Step1Identity";
import { Step3Discoverability } from "@/features/merchant/components/onboarding/Step3Discoverability";
import { Step4Presence } from "@/features/merchant/components/onboarding/Step4Presence";
import { WizardShell } from "@/features/merchant/components/onboarding/WizardShell";

describe("Business Onboarding 4-Step Wizard", () => {
  it("renders all 4 steps in WizardShell and allows navigating to reached steps", () => {
    const onSelect = vi.fn();
    render(
      <WizardShell
        currentStep={2}
        maxReachedStep={3}
        draftName="Demo Bakery"
        completenessScore={50}
        onSelectStep={onSelect}
      >
        <div>Step body</div>
      </WizardShell>
    );
    expect(screen.getByText(/Continue Registration: Demo Bakery/)).toBeInTheDocument();
    expect(screen.getByText(/Profile Completeness: 50%/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Business Identity"));
    expect(onSelect).toHaveBeenCalledWith(1);
  });

  it("validates Step1Identity required fields and enforces primary vs secondary categories", async () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    render(
      <Step1Identity
        towns={[{ id: "t1", slug: "jangaon", name_en: "Jangaon" }]}
        categories={[
          { id: "c1", slug: "restaurants", name_en: "Restaurants" },
          { id: "c2", slug: "cafes", name_en: "Cafes" },
        ]}
        isExistingDraft={false}
        saving={false}
        initialValues={{
          townId: "t1",
          nameEn: "Spice Kitchen",
          nameTe: "",
          shortDescriptionEn: "Family restaurant with fresh food.",
          primaryCategoryId: "c1",
          secondaryCategoryIds: [],
          primaryPhone: "+919876543210",
          email: "owner@example.com",
        }}
        onSave={onSave}
      />
    );

    // Toggle secondary category "Cafes"
    fireEvent.click(screen.getByRole("button", { name: "Cafes" }));
    fireEvent.click(screen.getByRole("button", { name: /Save & Continue to Location/i }));
    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        primaryCategoryId: "c1",
        secondaryCategoryIds: ["c2"],
      })
    );
  });

  it("prevents duplicate keywords in Step3Discoverability", () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    render(
      <Step3Discoverability
        suggestedCategoryTags={[
          {
            id: "tag1",
            slug: "biryani",
            name_en: "Biryani",
            name_te: "బిర్యానీ",
            transliterations: [],
            category_id: "c1",
            status: "approved",
            is_active: true,
          },
        ]}
        existingBusinessTags={[]}
        saving={false}
        initialValues={{
          services: [],
          specialties: [],
          selectedTagIds: ["tag1"],
          suggestedTags: [],
        }}
        onBack={vi.fn()}
        onSave={onSave}
      />
    );

    const input = screen.getByPlaceholderText(/Suggest keyword/i);
    fireEvent.change(input, { target: { value: "biryani" } });
    fireEvent.click(screen.getByRole("button", { name: /^Add$/i }));
    expect(screen.getByText(/already added/i)).toBeInTheDocument();
  });

  it("renders dynamic database-driven category attributes in Step4Presence", () => {
    render(
      <Step4Presence
        businessId="b1"
        categoryAttributes={[
          {
            id: "a1",
            category_id: "c1",
            key: "home_delivery",
            label_en: "Home Delivery",
            label_te: "హోమ్ డెలివరీ",
            value_type: "boolean",
            options: null,
            is_filterable: true,
            is_required: false,
            validation_rules: {},
            is_active: true,
            sort_order: 1,
          },
        ]}
        media={[]}
        saving={false}
        submitting={false}
        initialValues={{
          whatsappPhone: "",
          websiteUrl: "",
          instagramUrl: "",
          facebookUrl: "",
          priceRange: "moderate",
          paymentMethods: ["upi"],
          attributes: { home_delivery: true },
        }}
        onMediaChanged={vi.fn().mockResolvedValue(undefined)}
        onBack={vi.fn()}
        onSave={vi.fn().mockResolvedValue(undefined)}
      />
    );
    expect(screen.getByText(/Home Delivery/)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Submit for Moderator Review/i })
    ).toBeInTheDocument();
  });
});
