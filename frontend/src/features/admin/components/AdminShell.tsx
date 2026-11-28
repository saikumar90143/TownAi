"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BadgeCheck,
  Building2,
  ClipboardCheck,
  CreditCard,
  FileSearch,
  Flag,
  FolderTree,
  LayoutDashboard,
  Loader2,
  LogOut,
  MapPin,
  Megaphone,
  MessageSquare,
  Receipt,
  Shield,
  Tag,
  Users,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { merchantFetch } from "@/features/merchant/api";
import { cn } from "@/lib/utils";

export const ADMIN_NAV_ITEMS = [
  { href: "/admin", label: "Overview", icon: LayoutDashboard },
  { href: "/admin/approvals", label: "Business approvals", icon: ClipboardCheck },
  { href: "/admin/verifications", label: "Business verification", icon: BadgeCheck },
  { href: "/admin/users", label: "User management", icon: Users },
  { href: "/admin/roles", label: "Role management", icon: Shield },
  { href: "/admin/categories", label: "Categories & attributes", icon: FolderTree },
  { href: "/admin/tags", label: "Search tags", icon: Tag },
  { href: "/admin/towns", label: "Towns & areas", icon: MapPin },
  { href: "/admin/reviews", label: "Review moderation", icon: MessageSquare },
  { href: "/admin/reports", label: "Report management", icon: Flag },
  { href: "/admin/offers", label: "Offer moderation", icon: Tag },
  { href: "/admin/campaigns", label: "Sponsored search", icon: Megaphone },
  { href: "/admin/subscriptions", label: "Subscriptions", icon: CreditCard },
  { href: "/admin/payments", label: "Payment records", icon: Receipt },
  { href: "/admin/analytics", label: "Analytics & activity", icon: Activity },
  { href: "/admin/audit-logs", label: "Audit logs", icon: FileSearch },
] as const;

interface AuthProfile {
  id: string;
  phone_e164: string | null;
  email: string | null;
  roles: Array<{ role: string; town_id: string | null }>;
}

const ADMIN_ROLE_SET = new Set(["moderator", "admin", "super_admin"]);

function normalizePhone(raw: string): string {
  const cleaned = raw.replace(/[\s\-()]+/g, "").trim();
  if (/^[6-9]\d{9}$/.test(cleaned)) return `+91${cleaned}`;
  if (/^0[6-9]\d{9}$/.test(cleaned)) return `+91${cleaned.slice(1)}`;
  if (/^91[6-9]\d{9}$/.test(cleaned)) return `+${cleaned}`;
  return cleaned;
}

export function AdminShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [checking, setChecking] = useState(true);
  const [profile, setProfile] = useState<AuthProfile | null>(null);

  // Inline Admin OTP Login
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [devOtp, setDevOtp] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    merchantFetch<AuthProfile>("/auth/me")
      .then(setProfile)
      .catch(() => setProfile(null))
      .finally(() => setChecking(false));
  }, []);

  useEffect(() => {
    if (!otpSent || secondsLeft <= 0) return;
    const t = window.setInterval(() => setSecondsLeft((s) => (s > 0 ? s - 1 : 0)), 1000);
    return () => window.clearInterval(t);
  }, [otpSent, secondsLeft]);

  async function handleRequestOtp(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setOtp("");
    const normalized = normalizePhone(phone);
    setPhone(normalized);
    try {
      const res = await merchantFetch<{
        expires_in_seconds: number;
        dev_otp_code?: string | null;
      }>("/auth/otp/request", {
        method: "POST",
        body: JSON.stringify({ phone_e164: normalized }),
      });
      setOtpSent(true);
      setSecondsLeft(res.expires_in_seconds || 120);
      setDevOtp(res.dev_otp_code ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send OTP.");
    } finally {
      setBusy(false);
    }
  }

  async function handleVerifyOtp(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const me = await merchantFetch<AuthProfile>("/auth/otp/verify", {
        method: "POST",
        body: JSON.stringify({ phone_e164: normalizePhone(phone), code: otp.trim() }),
      });
      setProfile(me);
      setOtp("");
      setOtpSent(false);
      setDevOtp(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleLogout() {
    await merchantFetch("/auth/logout", { method: "POST" }).catch(() => {});
    setProfile(null);
    setOtpSent(false);
    setOtp("");
    setDevOtp(null);
  }

  const hasAdminRole = Boolean(profile?.roles.some((r) => ADMIN_ROLE_SET.has(r.role)));

  return (
    <div className="min-h-dvh bg-slate-50">
      <header className="sticky top-0 z-20 border-b border-border bg-background px-4 py-3 md:px-6">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4">
          <Link href="/admin" className="flex items-center gap-2 font-bold text-foreground">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
              <Building2 className="h-4 w-4" aria-hidden="true" />
            </span>
            <span>TownPulse Admin Console</span>
          </Link>
          <div className="flex items-center gap-4 text-xs font-medium text-muted-foreground sm:text-sm">
            {profile && (
              <span className="hidden text-slate-600 sm:inline">
                {profile.phone_e164 ?? profile.email}
              </span>
            )}
            <Link href="/merchant" className="hover:text-foreground">
              Merchant Portal
            </Link>
            <Link href="/" className="hover:text-foreground">
              Customer Site
            </Link>
            {profile && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void handleLogout()}
                className="border-rose-200 text-rose-600 hover:bg-rose-50 hover:text-rose-700"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                Logout
              </Button>
            )}
          </div>
        </div>
      </header>

      {checking ? (
        <div className="flex min-h-[50vh] items-center justify-center text-sm text-slate-500">
          <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Checking admin session...
        </div>
      ) : !profile ? (
        <div className="mx-auto max-w-md px-4 py-12">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Shield className="h-5 w-5 text-slate-900" /> Admin Sign In
              </CardTitle>
              <CardDescription>
                Sign in with your authorized administrator or moderator mobile number.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {!otpSent ? (
                <form onSubmit={(e) => void handleRequestOtp(e)} className="space-y-4">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Admin Mobile Number
                    </label>
                    <Input
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="9876543210 or +919876543210"
                      required
                    />
                  </div>
                  {error && (
                    <p className="rounded-md bg-red-50 px-3 py-2 text-xs text-red-700">{error}</p>
                  )}
                  <Button type="submit" className="w-full" disabled={busy}>
                    {busy && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                    Send Admin OTP
                  </Button>
                </form>
              ) : (
                <form onSubmit={(e) => void handleVerifyOtp(e)} className="space-y-4">
                  <div className="flex items-center justify-between rounded-md bg-slate-50 px-3 py-2 text-xs">
                    <span>Sent to {phone}</span>
                    <span className="font-mono font-bold text-teal-700">
                      {secondsLeft > 0
                        ? `${String(Math.floor(secondsLeft / 60)).padStart(2, "0")}:${String(secondsLeft % 60).padStart(2, "0")}`
                        : "Expired"}
                    </span>
                  </div>
                  {devOtp && (
                    <div className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">
                      Local Dev OTP: <strong className="font-mono">{devOtp}</strong>
                    </div>
                  )}
                  <Input
                    value={otp}
                    onChange={(e) => setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    inputMode="numeric"
                    placeholder="Enter 6-digit OTP"
                    maxLength={6}
                    disabled={secondsLeft === 0}
                    required
                  />
                  {error && (
                    <p className="rounded-md bg-red-50 px-3 py-2 text-xs text-red-700">{error}</p>
                  )}
                  <div className="flex justify-between text-xs">
                    <button
                      type="button"
                      onClick={() => {
                        setOtpSent(false);
                        setOtp("");
                        setSecondsLeft(0);
                        setDevOtp(null);
                        setError(null);
                      }}
                      className="text-slate-600 hover:underline"
                    >
                      Change Phone
                    </button>
                  </div>
                  <Button
                    type="submit"
                    className="w-full"
                    disabled={busy || secondsLeft === 0 || otp.length !== 6}
                  >
                    {busy && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                    Sign In to Admin Console
                  </Button>
                </form>
              )}
            </CardContent>
          </Card>
        </div>
      ) : !hasAdminRole ? (
        <div className="mx-auto max-w-md px-4 py-12">
          <Card>
            <CardHeader>
              <CardTitle>Admin Access Required</CardTitle>
              <CardDescription>
                You are signed in as {profile.phone_e164 ?? profile.email}, which does not have
                moderator or admin permissions.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex gap-2">
              <Button variant="outline" onClick={() => void handleLogout()}>
                Sign Out &amp; Switch Account
              </Button>
            </CardContent>
          </Card>
        </div>
      ) : (
        <div className="mx-auto grid max-w-7xl gap-6 px-4 py-6 md:grid-cols-[230px_1fr] md:px-6">
          <aside aria-label="Admin navigation">
            <nav className="flex gap-1.5 overflow-x-auto pb-2 md:flex-col md:overflow-visible md:pb-0">
              {ADMIN_NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={cn(
                      "inline-flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                      active
                        ? "bg-slate-900 text-white"
                        : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                    )}
                  >
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </aside>

          <main className="min-w-0">{children}</main>
        </div>
      )}
    </div>
  );
}
