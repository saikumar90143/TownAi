import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  reactStrictMode: true,
  compress: true,
  images: {
    formats: ["image/avif", "image/webp"],
    deviceSizes: [360, 640, 768, 1024, 1280],
    imageSizes: [64, 128, 256, 384],
    minimumCacheTTL: 86400,
  },
  async headers() {
    let apiOrigin = "";
    try {
      if (process.env.NEXT_PUBLIC_API_BASE_URL) {
        apiOrigin = new URL(process.env.NEXT_PUBLIC_API_BASE_URL).origin;
      }
    } catch {
      apiOrigin = "";
    }
    const imgSrc = ["'self'", "data:", "https:", apiOrigin].filter(Boolean).join(" ");
    const connectSrc = ["'self'", "https:", apiOrigin].filter(Boolean).join(" ");

    const securityHeaders = [
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(self)" },
      {
        key: "Content-Security-Policy",
        value: `default-src 'self'; img-src ${imgSrc}; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src ${connectSrc}; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`,
      },
    ];
    return [
      {
        source: "/:path*",
        headers: securityHeaders,
      },
      {
        source: "/(en|te)/:townSlug",
        headers: [
          {
            key: "Cache-Control",
            value: "public, s-maxage=300, stale-while-revalidate=600",
          },
        ],
      },
      {
        source: "/(en|te)/:townSlug/categories/:path*",
        headers: [
          {
            key: "Cache-Control",
            value: "public, s-maxage=180, stale-while-revalidate=600",
          },
        ],
      },
      {
        source: "/(en|te)/:townSlug/b/:businessSlug",
        headers: [
          {
            key: "Cache-Control",
            value: "public, s-maxage=300, stale-while-revalidate=900",
          },
        ],
      },
      {
        source: "/(admin|merchant)/:path*",
        headers: [
          { key: "Cache-Control", value: "no-store, private" },
          { key: "X-Robots-Tag", value: "noindex, nofollow" },
        ],
      },
    ];
  },
};

export default nextConfig;
