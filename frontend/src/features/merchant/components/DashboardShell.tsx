"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  Briefcase,
  Clock,
  Compass,
  CreditCard,
  Image as ImageIcon,
  LayoutDashboard,
  LogOut,
  Package,
  Settings,
  Store,
  Tag,
  Users,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { merchantFetch } from "@/features/merchant/api";
import { cn } from "@/lib/utils";

interface DashboardShellProps {
  businessId: string;
  children: React.ReactNode;
}

export function DashboardShell({ businessId, children }: DashboardShellProps) {
  const pathname = usePathname();
  const router = useRouter();
  const base = `/merchant/${businessId}`;

  async function handleLogout() {
    await merchantFetch("/auth/logout", { method: "POST" }).catch(() => undefined);
    router.push("/merchant");
    router.refresh();
  }

  const navItems = [
    { href: base, label: "Overview", icon: LayoutDashboard },
    { href: `${base}/profile`, label: "Business profile", icon: Store },
    { href: `${base}/products`, label: "Products", icon: Package },
    { href: `${base}/services`, label: "Services", icon: Briefcase },
    { href: `${base}/hours`, label: "Opening hours", icon: Clock },
    { href: `${base}/media`, label: "Media library", icon: ImageIcon },
    { href: `${base}/offers`, label: "Offers", icon: Tag },
    { href: `${base}/engagement`, label: "Enquiries & engagement", icon: BarChart3 },
    { href: `${base}/subscription`, label: "Subscription", icon: CreditCard },
    { href: `${base}/team`, label: "Team", icon: Users },
    { href: `${base}/settings`, label: "Settings", icon: Settings },
  ];

  return (
    <div className="min-h-dvh bg-slate-50">
      <header className="sticky top-0 z-20 border-b border-border bg-background px-4 py-3 sm:px-6">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3">
          <Link href="/merchant" className="flex items-center gap-2 font-bold text-foreground">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <Compass className="h-4 w-4" aria-hidden="true" />
            </span>
            <span>TownPulse Merchant</span>
          </Link>
          <div className="flex items-center gap-3 text-xs sm:text-sm">
            <Link href="/merchant/onboarding" className="font-medium text-primary hover:underline">
              + Register business
            </Link>
            <Link href="/" className="text-muted-foreground hover:text-foreground">
              Customer site
            </Link>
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
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[240px_1fr]">
        <aside aria-label="Business dashboard navigation">
          <nav className="flex gap-1.5 overflow-x-auto pb-2 lg:flex-col lg:overflow-visible lg:pb-0">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "inline-flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                    active
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:bg-secondary hover:text-foreground"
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
    </div>
  );
}
