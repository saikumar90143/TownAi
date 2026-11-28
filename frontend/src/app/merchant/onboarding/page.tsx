"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Phone } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  merchantFetch,
  type AreaRef,
  type BusinessRecord,
  type CategoryRef,
  type OnboardingStateResponse,
  type TagRef,
  type TownRef,
} from "@/features/merchant/api";
import {
  Step1Identity,
  type Step1Values,
} from "@/features/merchant/components/onboarding/Step1Identity";
import {
  Step2LocationMap,
  type Step2Values,
} from "@/features/merchant/components/onboarding/Step2LocationMap";
import {
  Step3Discoverability,
  type Step3Values,
} from "@/features/merchant/components/onboarding/Step3Discoverability";
import {
  Step4Presence,
  type Step4Values,
} from "@/features/merchant/components/onboarding/Step4Presence";
import { WizardShell } from "@/features/merchant/components/onboarding/WizardShell";

interface AuthMeUser {
  id: string;
  phone_e164: string | null;
  full_name: string | null;
}

function normalizePhoneInput(raw: string): string {
  const cleaned = raw.replace(/[\s\-()]+/g, "").trim();
  if (/^[6-9]\d{9}$/.test(cleaned)) return `+91${cleaned}`;
  if (/^0[6-9]\d{9}$/.test(cleaned)) return `+91${cleaned.slice(1)}`;
  if (/^91[6-9]\d{9}$/.test(cleaned)) return `+${cleaned}`;
  return cleaned;
}

export default function BusinessOnboardingPage() {
  const router = useRouter();

  const [checkingAuth, setCheckingAuth] = useState(true);
  const [user, setUser] = useState<AuthMeUser | null>(null);

  // OTP Login state
  const [otpPhone, setOtpPhone] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [resendCooldown, setResendCooldown] = useState(0);
  const [devOtpCode, setDevOtpCode] = useState<string | null>(null);
  const [authBusy, setAuthBusy] = useState(false);
  const [authMsg, setAuthMsg] = useState<string | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);

  // Reference & Draft state
  const [towns, setTowns] = useState<TownRef[]>([]);
  const [categories, setCategories] = useState<CategoryRef[]>([]);
  const [areas, setAreas] = useState<AreaRef[]>([]);
  const [categoryTags, setCategoryTags] = useState<TagRef[]>([]);
  const [existingDrafts, setExistingDrafts] = useState<BusinessRecord[]>([]);

  const [onboarding, setOnboarding] = useState<OnboardingStateResponse | null>(null);
  const [currentStep, setCurrentStep] = useState<number>(1);
  const [saving, setSaving] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [pageError, setPageError] = useState<string | null>(null);

  const loadReferenceData = useCallback(async () => {
    const [tList, cList] = await Promise.all([
      merchantFetch<TownRef[]>("/towns"),
      merchantFetch<CategoryRef[]>("/categories"),
    ]);
    setTowns(tList);
    setCategories(cList);
  }, []);

  const syncUrl = useCallback((draftId: string | null, step: number) => {
    if (typeof window === "undefined") return;
    const url = new URL(window.location.href);
    if (draftId) {
      url.searchParams.set("draftId", draftId);
      url.searchParams.set("step", String(step));
      url.searchParams.delete("new");
    } else {
      url.searchParams.delete("draftId");
      url.searchParams.delete("step");
    }
    window.history.replaceState(null, "", url.pathname + url.search);
  }, []);

  const loadDraftById = useCallback(
    async (businessId: string, preferredStep?: number | null) => {
      const state = await merchantFetch<OnboardingStateResponse>(
        `/businesses/${businessId}/onboarding`
      );
      setOnboarding(state);
      const savedStep = Math.min(Math.max(state.business.onboarding_step ?? 1, 1), 4);
      const nextStep =
        preferredStep && preferredStep >= 1 && preferredStep <= 4 ? preferredStep : savedStep;
      setCurrentStep(nextStep);
      syncUrl(state.business.id, nextStep);
    },
    [syncUrl]
  );

  useEffect(() => {
    let active = true;
    async function bootstrap() {
      try {
        await loadReferenceData();
        const me = await merchantFetch<AuthMeUser>("/auth/me");
        if (!active) return;
        setUser(me);
        const mine = await merchantFetch<BusinessRecord[]>("/businesses/mine");
        if (!active) return;
        const drafts = mine.filter((b) => b.status === "draft");
        setExistingDrafts(drafts);

        const params =
          typeof window !== "undefined" ? new URLSearchParams(window.location.search) : null;
        const requestedDraftId = params?.get("draftId");
        const requestedStepRaw = params?.get("step");
        const requestedStep = requestedStepRaw ? Number.parseInt(requestedStepRaw, 10) : null;
        const forceNew = params?.get("new") === "1";

        if (requestedDraftId) {
          await loadDraftById(requestedDraftId, Number.isNaN(requestedStep) ? null : requestedStep);
        } else if (!forceNew && drafts[0]) {
          await loadDraftById(drafts[0].id, Number.isNaN(requestedStep) ? null : requestedStep);
        }
      } catch {
        // User not logged in yet
      } finally {
        if (active) setCheckingAuth(false);
      }
    }
    void bootstrap();
    return () => {
      active = false;
    };
  }, [loadReferenceData, loadDraftById]);

  useEffect(() => {
    if (onboarding?.business.id) {
      syncUrl(onboarding.business.id, currentStep);
    }
  }, [onboarding?.business.id, currentStep, syncUrl]);

  const activeTownId = onboarding?.business.town_id || towns[0]?.id || "";
  const activePrimaryCatId = onboarding?.business.primary_category_id || "";

  useEffect(() => {
    if (!activeTownId) return;
    merchantFetch<AreaRef[]>(`/towns/${activeTownId}/areas`)
      .then(setAreas)
      .catch(() => setAreas([]));
  }, [activeTownId]);

  useEffect(() => {
    if (!activePrimaryCatId) return;
    merchantFetch<TagRef[]>(`/categories/${activePrimaryCatId}/tags`)
      .then(setCategoryTags)
      .catch(() => setCategoryTags([]));
  }, [activePrimaryCatId]);

  useEffect(() => {
    if (!otpSent || (secondsLeft <= 0 && resendCooldown <= 0)) return;
    const timer = window.setInterval(() => {
      setSecondsLeft((s) => (s > 0 ? s - 1 : 0));
      setResendCooldown((c) => (c > 0 ? c - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [otpSent, secondsLeft, resendCooldown]);

  function formatCountdown(totalSeconds: number): string {
    const mins = Math.floor(totalSeconds / 60);
    const secs = totalSeconds % 60;
    return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }

  function handleChangePhone() {
    setOtpSent(false);
    setOtpCode("");
    setSecondsLeft(0);
    setResendCooldown(0);
    setDevOtpCode(null);
    setAuthMsg(null);
    setAuthError(null);
  }

  async function dispatchOtp(phoneInput: string) {
    setAuthBusy(true);
    setAuthMsg(null);
    setAuthError(null);
    setOtpCode("");
    setDevOtpCode(null);
    const normalized = normalizePhoneInput(phoneInput);
    setOtpPhone(normalized);
    try {
      const res = await merchantFetch<{
        message: string;
        expires_in_seconds: number;
        dev_otp_code?: string | null;
      }>("/auth/otp/request", {
        method: "POST",
        body: JSON.stringify({ phone_e164: normalized }),
      });
      const ttl = res.expires_in_seconds > 0 ? res.expires_in_seconds : 120;
      setOtpSent(true);
      setSecondsLeft(ttl);
      setResendCooldown(Math.min(30, ttl));
      setDevOtpCode(res.dev_otp_code ?? null);
      setAuthMsg(res.message);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Failed to send OTP.");
    } finally {
      setAuthBusy(false);
    }
  }

  async function handleRequestOtp(e: FormEvent) {
    e.preventDefault();
    await dispatchOtp(otpPhone);
  }

  async function handleVerifyOtp(e: FormEvent) {
    e.preventDefault();
    if (secondsLeft <= 0) {
      setAuthError("OTP has expired. Please click Resend OTP to get a new code.");
      return;
    }
    if (otpCode.trim().length !== 6) {
      setAuthError("Please enter the 6-digit verification code.");
      return;
    }
    setAuthBusy(true);
    setAuthError(null);
    const normalized = normalizePhoneInput(otpPhone);
    try {
      const me = await merchantFetch<AuthMeUser>("/auth/otp/verify", {
        method: "POST",
        body: JSON.stringify({
          phone_e164: normalized,
          code: otpCode.trim(),
        }),
      });
      setUser(me);
      setOtpCode("");
      setSecondsLeft(0);
      setDevOtpCode(null);
      const mine = await merchantFetch<BusinessRecord[]>("/businesses/mine").catch(() => []);
      setExistingDrafts(mine.filter((b) => b.status === "draft"));
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "OTP verification failed.");
    } finally {
      setAuthBusy(false);
    }
  }

  async function handleSaveStep1(vals: Step1Values) {
    setSaving(true);
    setPageError(null);
    try {
      if (!onboarding) {
        const created = await merchantFetch<OnboardingStateResponse>("/businesses/draft", {
          method: "POST",
          body: JSON.stringify({
            town_id: vals.townId,
            name_en: vals.nameEn.trim(),
            name_te: vals.nameTe.trim() || null,
            short_description_en: vals.shortDescriptionEn.trim(),
            primary_category_id: vals.primaryCategoryId,
            secondary_category_ids: vals.secondaryCategoryIds,
            primary_phone: vals.primaryPhone.trim() || null,
            email: vals.email.trim() || null,
          }),
        });
        setOnboarding(created);
        setCurrentStep(2);
      } else {
        const updated = await merchantFetch<OnboardingStateResponse>(
          `/businesses/${onboarding.business.id}/identity`,
          {
            method: "PATCH",
            body: JSON.stringify({
              name_en: vals.nameEn.trim(),
              name_te: vals.nameTe.trim() || null,
              short_description_en: vals.shortDescriptionEn.trim(),
              primary_category_id: vals.primaryCategoryId,
              secondary_category_ids: vals.secondaryCategoryIds,
              primary_phone: vals.primaryPhone.trim() || null,
              email: vals.email.trim() || null,
            }),
          }
        );
        setOnboarding(updated);
        setCurrentStep(2);
      }
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to save business identity.");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveStep2(vals: Step2Values) {
    if (!onboarding) return;
    setSaving(true);
    setPageError(null);
    try {
      const updated = await merchantFetch<OnboardingStateResponse>(
        `/businesses/${onboarding.business.id}/location`,
        {
          method: "PATCH",
          body: JSON.stringify({
            town_id: vals.townId,
            area_id: vals.areaId || null,
            address_line_en: vals.addressLineEn.trim() || null,
            landmark_en: vals.landmarkEn.trim() || null,
            has_physical_premises: vals.hasPhysicalPremises,
            location: vals.location,
            service_areas: vals.serviceAreas
              .filter((sa) => sa.areaId || sa.radiusKm)
              .map((sa) => ({
                area_id: sa.areaId || null,
                radius_km: sa.radiusKm ? Number(sa.radiusKm) : null,
                notes: sa.notes.trim() || null,
              })),
          }),
        }
      );
      setOnboarding(updated);
      setCurrentStep(3);
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to save location.");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveStep3(vals: Step3Values) {
    if (!onboarding) return;
    setSaving(true);
    setPageError(null);
    try {
      const updated = await merchantFetch<OnboardingStateResponse>(
        `/businesses/${onboarding.business.id}/discoverability`,
        {
          method: "PATCH",
          body: JSON.stringify({
            tag_ids: vals.selectedTagIds,
            suggested_tags: vals.suggestedTags.map((st) => ({
              name_en: st.nameEn,
              name_te: st.nameTe || null,
              transliterations: st.transliteration ? [st.transliteration] : [],
            })),
            services: vals.services
              .filter((s) => s.nameEn.trim().length >= 2)
              .map((s) => ({
                name_en: s.nameEn.trim(),
                name_te: s.nameTe.trim() || null,
                price_paise: s.priceRupees ? Math.round(Number(s.priceRupees) * 100) : null,
              })),
            specialties: vals.specialties
              .filter((s) => s.nameEn.trim().length >= 2)
              .map((s) => ({
                name_en: s.nameEn.trim(),
                name_te: s.nameTe.trim() || null,
                price_paise: s.priceRupees ? Math.round(Number(s.priceRupees) * 100) : null,
              })),
          }),
        }
      );
      setOnboarding(updated);
      setCurrentStep(4);
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to save discoverability.");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveStep4(vals: Step4Values, submitAfterSave: boolean) {
    if (!onboarding) return;
    if (submitAfterSave) setSubmitting(true);
    else setSaving(true);
    setPageError(null);
    try {
      const socialLinks: Record<string, string> = {};
      if (vals.instagramUrl.trim()) socialLinks.instagram = vals.instagramUrl.trim();
      if (vals.facebookUrl.trim()) socialLinks.facebook = vals.facebookUrl.trim();

      const updated = await merchantFetch<OnboardingStateResponse>(
        `/businesses/${onboarding.business.id}/presence`,
        {
          method: "PATCH",
          body: JSON.stringify({
            whatsapp_phone: vals.whatsappPhone.trim() || null,
            website_url: vals.websiteUrl.trim() || null,
            social_links: socialLinks,
            price_range: vals.priceRange || null,
            payment_methods: vals.paymentMethods,
            attributes: vals.attributes,
          }),
        }
      );
      setOnboarding(updated);

      if (submitAfterSave) {
        await merchantFetch(`/businesses/${onboarding.business.id}/submit`, { method: "POST" });
        router.push(`/merchant/${onboarding.business.id}`);
      }
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Failed to save presence details.");
    } finally {
      setSaving(false);
      setSubmitting(false);
    }
  }

  if (checkingAuth) {
    return (
      <div className="flex min-h-[50vh] items-center justify-center text-slate-600">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-teal-600" />
        Loading business registration...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="mx-auto max-w-md px-4 py-12">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Phone className="h-5 w-5 text-teal-600" /> Verify Account Phone
            </CardTitle>
            <CardDescription>
              Sign in with your mobile number via OTP to start or resume your business registration.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {!otpSent ? (
              <form onSubmit={(e) => void handleRequestOtp(e)} className="space-y-4">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Mobile Number (10-digit Indian number or +91...)
                  </label>
                  <Input
                    value={otpPhone}
                    onChange={(e) => setOtpPhone(e.target.value)}
                    placeholder="9876543210 or +919876543210"
                    required
                  />
                </div>
                {authError && (
                  <p className="rounded-md bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
                    {authError}
                  </p>
                )}
                {authMsg && <p className="text-xs text-slate-700">{authMsg}</p>}
                <Button type="submit" className="w-full" disabled={authBusy}>
                  {authBusy && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                  Send Verification OTP
                </Button>
              </form>
            ) : (
              <form onSubmit={(e) => void handleVerifyOtp(e)} className="space-y-4">
                <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                  <span className="font-medium text-slate-700">Sent to {otpPhone}</span>
                  <span
                    className={`font-mono font-bold ${
                      secondsLeft === 0
                        ? "text-red-600"
                        : secondsLeft <= 30
                          ? "text-amber-600"
                          : "text-teal-700"
                    }`}
                  >
                    {secondsLeft > 0 ? `Expires in ${formatCountdown(secondsLeft)}` : "OTP Expired"}
                  </span>
                </div>

                {devOtpCode && (
                  <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                    Local Dev OTP: <strong className="font-mono">{devOtpCode}</strong>
                  </div>
                )}

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Enter 6-Digit OTP
                  </label>
                  <Input
                    value={otpCode}
                    onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    placeholder="123456"
                    maxLength={6}
                    disabled={secondsLeft === 0}
                    required
                  />
                </div>

                {secondsLeft === 0 && (
                  <p className="rounded-md bg-amber-50 px-3 py-2 text-xs font-medium text-amber-800">
                    Your 2-minute OTP has expired. Click Resend OTP to receive a fresh code.
                  </p>
                )}
                {authError && (
                  <p className="rounded-md bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
                    {authError}
                  </p>
                )}
                {authMsg && !authError && <p className="text-xs text-slate-600">{authMsg}</p>}

                <div className="flex items-center justify-between text-xs">
                  <button
                    type="button"
                    onClick={handleChangePhone}
                    disabled={authBusy}
                    className="font-medium text-slate-600 hover:text-slate-900 hover:underline"
                  >
                    Change Phone
                  </button>
                  <button
                    type="button"
                    onClick={() => void dispatchOtp(otpPhone)}
                    disabled={authBusy || resendCooldown > 0}
                    className="font-semibold text-teal-700 hover:underline disabled:cursor-not-allowed disabled:text-slate-400"
                  >
                    {resendCooldown > 0
                      ? `Resend OTP in ${formatCountdown(resendCooldown)}`
                      : "Resend OTP"}
                  </button>
                </div>

                <Button
                  type="submit"
                  className="w-full"
                  disabled={authBusy || secondsLeft === 0 || otpCode.length !== 6}
                >
                  {authBusy && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                  Verify &amp; Continue
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      </div>
    );
  }

  const maxReachedStep = onboarding
    ? Math.max(onboarding.business.onboarding_step ?? 1, currentStep)
    : 1;

  return (
    <WizardShell
      currentStep={currentStep}
      maxReachedStep={maxReachedStep}
      draftName={onboarding?.business.name_en}
      completenessScore={onboarding?.business.completeness.score}
      onSelectStep={setCurrentStep}
    >
      {/* Resume Existing Drafts Banner */}
      {!onboarding && existingDrafts.length > 0 && (
        <div className="mb-6 rounded-xl border border-teal-200 bg-teal-50/70 p-4">
          <p className="text-sm font-semibold text-teal-900">Resume an unfinished draft</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {existingDrafts.map((d) => (
              <Button
                key={d.id}
                type="button"
                variant="outline"
                size="sm"
                className="bg-white"
                onClick={() => void loadDraftById(d.id)}
              >
                Resume &ldquo;{d.name_en}&rdquo; (Step {d.onboarding_step ?? 1}/4)
              </Button>
            ))}
          </div>
        </div>
      )}

      {/* Active Draft Bar */}
      {onboarding && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600">
          <span>
            Editing draft: <strong className="text-slate-900">{onboarding.business.name_en}</strong>{" "}
            (saved automatically on each step)
          </span>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => {
              setOnboarding(null);
              setCurrentStep(1);
              if (typeof window !== "undefined") {
                window.history.replaceState(null, "", "/merchant/onboarding?new=1");
              }
            }}
          >
            + Start new business
          </Button>
        </div>
      )}

      {pageError && (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
          {pageError}
        </div>
      )}

      {currentStep === 1 && (
        <Step1Identity
          key={onboarding?.business.id ?? "new-step1"}
          towns={towns}
          categories={categories}
          isExistingDraft={Boolean(onboarding)}
          verifiedAccountPhone={user.phone_e164}
          saving={saving}
          initialValues={{
            townId: onboarding?.business.town_id || towns[0]?.id || "",
            nameEn: onboarding?.business.name_en || "",
            nameTe: onboarding?.business.name_te || "",
            shortDescriptionEn: onboarding?.business.short_description_en || "",
            primaryCategoryId:
              onboarding?.business.primary_category_id ||
              onboarding?.business.category_ids[0] ||
              "",
            secondaryCategoryIds: onboarding?.business.secondary_category_ids || [],
            primaryPhone: onboarding?.business.primary_phone || "",
            email: onboarding?.business.email || "",
          }}
          onSave={handleSaveStep1}
        />
      )}

      {currentStep === 2 && onboarding && (
        <Step2LocationMap
          key={`step2-${onboarding.business.id}`}
          areas={areas}
          saving={saving}
          initialValues={{
            townId: onboarding.business.town_id,
            areaId: onboarding.business.area_id || "",
            addressLineEn: onboarding.business.address_line_en || "",
            landmarkEn: onboarding.business.landmark_en || "",
            hasPhysicalPremises: onboarding.business.has_physical_premises ?? true,
            location: onboarding.business.location,
            serviceAreas: onboarding.service_areas.map((sa) => ({
              areaId: sa.area_id || "",
              radiusKm: sa.radius_km ? String(sa.radius_km) : "",
              notes: sa.notes || "",
            })),
          }}
          onBack={() => setCurrentStep(1)}
          onSave={handleSaveStep2}
        />
      )}

      {currentStep === 3 && onboarding && (
        <Step3Discoverability
          key={`step3-${onboarding.business.id}`}
          suggestedCategoryTags={categoryTags}
          existingBusinessTags={onboarding.tags}
          saving={saving}
          initialValues={{
            services: onboarding.services.map((s) => ({
              nameEn: s.name_en,
              nameTe: s.name_te || "",
              priceRupees: s.price_paise != null ? String(Math.round(s.price_paise / 100)) : "",
            })),
            specialties: onboarding.specialties.map((s) => ({
              nameEn: s.name_en,
              nameTe: s.name_te || "",
              priceRupees: s.price_paise != null ? String(Math.round(s.price_paise / 100)) : "",
            })),
            selectedTagIds: onboarding.tags
              .filter((t) => categoryTags.some((ct) => ct.id === t.tag_id))
              .map((t) => t.tag_id),
            suggestedTags: [],
          }}
          onBack={() => setCurrentStep(2)}
          onSave={handleSaveStep3}
        />
      )}

      {currentStep === 4 && onboarding && (
        <Step4Presence
          key={`step4-${onboarding.business.id}-${onboarding.media.length}`}
          businessId={onboarding.business.id}
          categoryAttributes={onboarding.category_attributes}
          media={onboarding.media}
          saving={saving}
          submitting={submitting}
          initialValues={{
            whatsappPhone: onboarding.business.whatsapp_phone || "",
            websiteUrl: onboarding.business.website_url || "",
            instagramUrl: onboarding.business.social_links?.instagram || "",
            facebookUrl: onboarding.business.social_links?.facebook || "",
            priceRange: onboarding.business.price_range || "",
            paymentMethods: onboarding.business.payment_methods || [],
            attributes: onboarding.business.attributes || {},
          }}
          onMediaChanged={() => loadDraftById(onboarding.business.id)}
          onBack={() => setCurrentStep(3)}
          onSave={handleSaveStep4}
        />
      )}
    </WizardShell>
  );
}
