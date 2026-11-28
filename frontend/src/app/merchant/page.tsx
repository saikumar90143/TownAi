"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { Building2, Loader2, LogOut, Plus, Store } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { type BusinessRecord, merchantFetch } from "@/features/merchant/api";

interface MeProfile {
  id: string;
  phone_e164: string | null;
  email: string | null;
  roles: Array<{ role: string }>;
}

function normalizePhone(raw: string): string {
  const cleaned = raw.replace(/[\s\-()]+/g, "").trim();
  if (/^[6-9]\d{9}$/.test(cleaned)) return `+91${cleaned}`;
  if (/^0[6-9]\d{9}$/.test(cleaned)) return `+91${cleaned.slice(1)}`;
  if (/^91[6-9]\d{9}$/.test(cleaned)) return `+${cleaned}`;
  return cleaned;
}

export default function MerchantPortalIndexPage() {
  const [checking, setChecking] = useState(true);
  const [profile, setProfile] = useState<MeProfile | null>(null);
  const [businesses, setBusinesses] = useState<BusinessRecord[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Inline Merchant OTP Login state
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [devOtp, setDevOtp] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);

  async function loadSessionAndBusinesses() {
    setChecking(true);
    setLoadError(null);
    try {
      const me = await merchantFetch<MeProfile>("/auth/me");
      setProfile(me);
      const mine = await merchantFetch<BusinessRecord[]>("/businesses/mine");
      setBusinesses(mine);
    } catch {
      setProfile(null);
      setBusinesses([]);
    } finally {
      setChecking(false);
    }
  }

  useEffect(() => {
    void loadSessionAndBusinesses();
  }, []);

  useEffect(() => {
    if (!otpSent || secondsLeft <= 0) return;
    const t = window.setInterval(() => setSecondsLeft((s) => (s > 0 ? s - 1 : 0)), 1000);
    return () => window.clearInterval(t);
  }, [otpSent, secondsLeft]);

  async function handleRequestOtp(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setAuthError(null);
    setOtp("");
    setDevOtp(null);
    try {
      const normalized = normalizePhone(phone);
      setPhone(normalized);
      const res = await merchantFetch<{
        expires_in_seconds?: number;
        dev_otp_code?: string | null;
      }>("/auth/otp/request", {
        method: "POST",
        body: JSON.stringify({ phone_e164: normalized }),
      });
      setOtpSent(true);
      setSecondsLeft(res.expires_in_seconds ?? 120);
      if (res.dev_otp_code) setDevOtp(res.dev_otp_code);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Could not send OTP.");
    } finally {
      setBusy(false);
    }
  }

  async function handleVerifyOtp(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setAuthError(null);
    try {
      await merchantFetch("/auth/otp/verify", {
        method: "POST",
        body: JSON.stringify({ phone_e164: normalizePhone(phone), code: otp.trim() }),
      });
      setOtpSent(false);
      setOtp("");
      setSecondsLeft(0);
      setDevOtp(null);
      await loadSessionAndBusinesses();
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Invalid or expired OTP.");
    } finally {
      setBusy(false);
    }
  }

  async function handleLogout() {
    await merchantFetch("/auth/logout", { method: "POST" }).catch(() => undefined);
    setProfile(null);
    setBusinesses([]);
    setPhone("");
    setOtp("");
    setOtpSent(false);
    setSecondsLeft(0);
    setDevOtp(null);
    setAuthError(null);
  }

  const mm = String(Math.floor(secondsLeft / 60)).padStart(2, "0");
  const ss = String(secondsLeft % 60).padStart(2, "0");

  if (checking) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-12 sm:px-6">
        <Card className="p-6 text-sm text-muted-foreground">Checking your session...</Card>
      </main>
    );
  }

  if (!profile) {
    return (
      <main className="mx-auto max-w-md px-4 py-12 sm:px-6">
        <Card>
          <CardHeader>
            <div className="mb-2 flex items-center gap-2 text-primary">
              <Store className="h-5 w-5" aria-hidden="true" />
              <span className="text-xs font-semibold uppercase tracking-wide">Merchant Portal</span>
            </div>
            <CardTitle>Sign in to manage your business</CardTitle>
            <CardDescription>
              Enter the mobile number you used to register your business to view and manage your
              listings.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {authError ? (
              <p className="rounded-md bg-rose-50 p-3 text-xs text-rose-700" role="alert">
                {authError}
              </p>
            ) : null}

            {!otpSent ? (
              <form onSubmit={(e) => void handleRequestOtp(e)} className="space-y-3">
                <div className="space-y-1">
                  <label htmlFor="merchant-phone" className="text-xs font-medium text-foreground">
                    Mobile Number
                  </label>
                  <Input
                    id="merchant-phone"
                    type="tel"
                    required
                    placeholder="e.g. 9014386620 or +919014386620"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                  />
                </div>
                <Button type="submit" className="w-full" disabled={busy}>
                  {busy ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
                  Send OTP
                </Button>
              </form>
            ) : (
              <form onSubmit={(e) => void handleVerifyOtp(e)} className="space-y-3">
                <p className="text-xs text-muted-foreground">
                  OTP sent to <span className="font-medium text-foreground">{phone}</span>.{" "}
                  {secondsLeft > 0 ? (
                    <span>
                      Expires in{" "}
                      <strong className="text-foreground">
                        {mm}:{ss}
                      </strong>
                    </span>
                  ) : (
                    <span className="font-medium text-rose-600">OTP expired</span>
                  )}
                </p>
                {devOtp ? (
                  <p className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">
                    Dev OTP: <strong>{devOtp}</strong>
                  </p>
                ) : null}
                <Input
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  required
                  placeholder="Enter 6-digit OTP"
                  value={otp}
                  onChange={(e) => setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))}
                />
                <div className="flex items-center justify-between text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      setOtpSent(false);
                      setOtp("");
                      setSecondsLeft(0);
                      setDevOtp(null);
                      setAuthError(null);
                    }}
                    className="text-muted-foreground hover:underline"
                  >
                    Change phone
                  </button>
                  {secondsLeft === 0 ? (
                    <button
                      type="button"
                      onClick={(e) => void handleRequestOtp(e as unknown as FormEvent)}
                      className="font-medium text-primary hover:underline"
                    >
                      Resend OTP
                    </button>
                  ) : null}
                </div>
                <Button
                  type="submit"
                  className="w-full"
                  disabled={busy || secondsLeft === 0 || otp.length !== 6}
                >
                  {busy ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
                  Verify &amp; Sign In
                </Button>
              </form>
            )}

            <div className="border-t border-border pt-3 text-center text-xs text-muted-foreground">
              New business owner?{" "}
              <Link
                href="/merchant/onboarding"
                className="font-semibold text-primary hover:underline"
              >
                Register a new business
              </Link>
            </div>
          </CardContent>
        </Card>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-4xl space-y-6 px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Merchant Portal</h1>
          <p className="text-sm text-muted-foreground">
            Manage your town listings, hours, photos, offers, and team.
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            Signed in as{" "}
            <span className="font-medium text-foreground">
              {profile.phone_e164 ?? profile.email}
            </span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void handleLogout()}>
            <LogOut className="h-4 w-4" aria-hidden="true" />
            Sign out
          </Button>
          <Link href="/merchant/onboarding" className={buttonVariants()}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Register a business
          </Link>
        </div>
      </div>

      {loadError ? (
        <Card className="p-6 text-sm text-rose-600">{loadError}</Card>
      ) : businesses.length === 0 ? (
        <Card className="p-8 text-center">
          <Building2 className="mx-auto mb-3 h-8 w-8 text-primary" aria-hidden="true" />
          <p className="text-sm text-muted-foreground">
            No businesses are linked to{" "}
            <span className="font-medium text-foreground">
              {profile.phone_e164 ?? profile.email}
            </span>
            .
          </p>
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            <Button variant="outline" onClick={() => void handleLogout()}>
              Sign in with a different phone
            </Button>
            <Link href="/merchant/onboarding" className={buttonVariants()}>
              Register your first business
            </Link>
          </div>
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {businesses.map((b) => (
            <Card key={b.id} className="flex flex-col justify-between gap-4 p-5">
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="font-semibold text-foreground">{b.name_en}</h2>
                  <Badge variant={b.status === "published" ? "verified" : "demo"}>
                    {b.status.replace("_", " ")}
                  </Badge>
                </div>
                <p className="text-xs text-muted-foreground">
                  Completeness: {b.completeness.score}%
                </p>
              </div>
              <Link href={`/merchant/${b.id}`} className={buttonVariants({ variant: "outline" })}>
                Open dashboard
              </Link>
            </Card>
          ))}
        </div>
      )}
    </main>
  );
}
