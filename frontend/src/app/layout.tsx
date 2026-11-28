import type { Metadata, Viewport } from "next";
import { Inter, Noto_Sans_Telugu } from "next/font/google";

import { WebVitalsReporter } from "@/components/analytics/WebVitalsReporter";
import { SITE_URL } from "@/lib/seo";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const notoSansTelugu = Noto_Sans_Telugu({
  subsets: ["telugu"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-telugu",
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: "TownPulse — Local Town Discovery",
    template: "%s | TownPulse",
  },
  description:
    "Discover verified local businesses, shops, clinics, restaurants, offers, and services in your town.",
  openGraph: {
    siteName: "TownPulse",
    type: "website",
    locale: "en_IN",
  },
  twitter: {
    card: "summary",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${inter.variable} ${notoSansTelugu.variable}`}>
      <body className="min-h-dvh antialiased">
        {children}
        <WebVitalsReporter />
      </body>
    </html>
  );
}
