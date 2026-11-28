import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import {
  BadgeCheck,
  Clock,
  ExternalLink,
  MapPin,
  MessageCircle,
  Navigation,
  Phone,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { OfferCard } from "@/features/discovery/components/OfferCard";
import { ShareButton } from "@/features/discovery/components/ShareButton";
import {
  fetchLiveBusinessProfile,
  resolvePublicMediaUrl,
  resolveTown,
} from "@/features/discovery/api";
import {
  getAreasForTown,
  getBusinessBySlug,
  getCategoryBySlug,
  getOffersForTown,
} from "@/features/discovery/demo-data";
import { getDictionary, isLocale, pickLocalized } from "@/lib/i18n";
import { absoluteUrl, buildBreadcrumbJsonLd, safeJsonLd } from "@/lib/seo";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; townSlug: string; businessSlug: string }>;
}): Promise<Metadata> {
  const { locale, townSlug, businessSlug } = await params;
  if (!isLocale(locale)) return {};
  const liveBiz = await fetchLiveBusinessProfile(townSlug, businessSlug);
  if (liveBiz) {
    const name = pickLocalized(liveBiz.name_en, liveBiz.name_te ?? undefined, locale);
    return { title: name, description: liveBiz.short_description_en ?? "" };
  }
  const biz = getBusinessBySlug(townSlug, businessSlug);
  if (!biz) return {};

  const name = pickLocalized(biz.nameEn, biz.nameTe, locale);
  const desc = pickLocalized(biz.shortDescriptionEn, biz.shortDescriptionTe, locale);
  return {
    title: name,
    description: desc,
    alternates: {
      canonical: `/${locale}/${townSlug}/b/${businessSlug}`,
      languages: {
        en: `/en/${townSlug}/b/${businessSlug}`,
        te: `/te/${townSlug}/b/${businessSlug}`,
      },
    },
    openGraph: {
      title: name,
      description: desc,
      url: `/${locale}/${townSlug}/b/${businessSlug}`,
      type: "website",
      locale: locale === "te" ? "te_IN" : "en_IN",
    },
  };
}

export default async function BusinessProfilePage({
  params,
}: {
  params: Promise<{ locale: string; townSlug: string; businessSlug: string }>;
}) {
  const { locale, townSlug, businessSlug } = await params;
  if (!isLocale(locale)) notFound();
  const town = await resolveTown(townSlug);
  if (!town) notFound();

  const liveBiz = town.isLive ? await fetchLiveBusinessProfile(townSlug, businessSlug) : null;
  if (liveBiz) {
    const name = pickLocalized(liveBiz.name_en, liveBiz.name_te ?? undefined, locale);
    const desc = pickLocalized(
      liveBiz.short_description_en ?? "",
      liveBiz.short_description_te ?? undefined,
      locale
    );
    const townName = pickLocalized(town.nameEn, town.nameTe, locale);
    const base = `/${locale}/${townSlug}`;
    const logoMedia = liveBiz.media?.find((m) => m.media_type === "logo");
    const coverMedia = liveBiz.media?.find((m) => m.media_type === "cover" || m.is_cover);
    const galleryMedia = (liveBiz.media ?? []).filter(
      (m) => m.media_type === "photo" && m.id !== coverMedia?.id && m.id !== logoMedia?.id
    );
    const logoUrl = resolvePublicMediaUrl(logoMedia?.storage_key);
    const coverUrl = resolvePublicMediaUrl(coverMedia?.storage_key);
    const dayNames = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
    const nameWords = (liveBiz.name_en || name).trim().split(/\s+/).filter(Boolean);
    const initials =
      nameWords.length >= 2
        ? `${nameWords[0]?.[0] ?? ""}${nameWords[1]?.[0] ?? ""}`.toUpperCase()
        : (nameWords[0] ?? "TP").slice(0, 2).toUpperCase();
    return (
      <div className="space-y-6">
        <nav className="text-xs text-muted-foreground">
          <Link href={base} className="hover:underline">
            {townName}
          </Link>{" "}
          / <span className="text-foreground">{name}</span>
        </nav>

        <Card className="overflow-hidden">
          {coverUrl && (
            <img
              src={coverUrl}
              alt={`${name} cover`}
              className="h-44 w-full object-cover sm:h-56"
            />
          )}
          <div className="p-6 space-y-4">
            <div className="flex flex-wrap items-center gap-3">
              {logoUrl ? (
                <img
                  src={logoUrl}
                  alt={`${name} logo`}
                  className="h-16 w-16 shrink-0 rounded-xl border border-slate-200 bg-white object-cover"
                />
              ) : (
                <span
                  aria-hidden="true"
                  className="flex h-16 w-16 shrink-0 items-center justify-center rounded-xl border border-primary/20 bg-primary/10 text-xl font-bold tracking-wide text-primary"
                >
                  {initials}
                </span>
              )}
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-2xl font-bold text-slate-900">{name}</h1>
                {liveBiz.is_verified && (
                  <Badge variant="verified">
                    <BadgeCheck className="h-3.5 w-3.5" /> Verified
                  </Badge>
                )}
                {liveBiz.price_range && (
                  <Badge variant="outline" className="capitalize">
                    {liveBiz.price_range}
                  </Badge>
                )}
              </div>
            </div>
            {desc && <p className="text-sm text-slate-700">{desc}</p>}
            {(liveBiz.address_line_en || liveBiz.landmark_en) && (
              <p className="flex items-center gap-1.5 text-sm text-slate-600">
                <MapPin className="h-4 w-4 text-teal-600" />
                {[liveBiz.address_line_en, liveBiz.landmark_en].filter(Boolean).join(" · ")}
              </p>
            )}
            <div className="flex flex-wrap gap-2 pt-2">
              {liveBiz.primary_phone && (
                <a
                  href={`tel:${liveBiz.primary_phone}`}
                  className={buttonVariants({ variant: "default", size: "sm" })}
                >
                  <Phone className="mr-1.5 h-4 w-4" /> Call {liveBiz.primary_phone}
                </a>
              )}
              {liveBiz.whatsapp_phone && (
                <a
                  href={`https://wa.me/${liveBiz.whatsapp_phone.replace(/\D/g, "")}`}
                  target="_blank"
                  rel="noreferrer"
                  className={buttonVariants({ variant: "outline", size: "sm" })}
                >
                  <MessageCircle className="mr-1.5 h-4 w-4" /> WhatsApp
                </a>
              )}
              {liveBiz.website_url && (
                <a
                  href={liveBiz.website_url}
                  target="_blank"
                  rel="noreferrer"
                  className={buttonVariants({ variant: "outline", size: "sm" })}
                >
                  <ExternalLink className="mr-1.5 h-4 w-4" /> Website
                </a>
              )}
            </div>
          </div>
        </Card>

        {liveBiz.catalog_items.length > 0 && (
          <Card className="p-6 space-y-3">
            <h2 className="text-base font-bold text-slate-900">
              Menu, Products &amp; Services ({liveBiz.catalog_items.length})
            </h2>
            <ul className="divide-y text-sm">
              {liveBiz.catalog_items.map((item) => (
                <li key={item.id} className="flex items-start justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium text-slate-900">
                        {pickLocalized(item.name_en, item.name_te ?? item.name_en, locale)}
                      </span>
                      <Badge variant="outline" className="capitalize text-[11px]">
                        {item.item_type}
                      </Badge>
                    </div>
                    {item.description_en && (
                      <p className="mt-0.5 text-xs text-slate-600">{item.description_en}</p>
                    )}
                  </div>
                  {item.price_paise != null && (
                    <span className="shrink-0 font-semibold text-primary">
                      ₹{(item.price_paise / 100).toFixed(0)}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        )}

        {galleryMedia.length > 0 && (
          <Card className="p-6 space-y-3">
            <h2 className="text-base font-bold text-slate-900">Photos &amp; Gallery</h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {galleryMedia.map((m) => {
                const imgUrl = resolvePublicMediaUrl(m.storage_key);
                if (!imgUrl) return null;
                return (
                  <img
                    key={m.id}
                    src={imgUrl}
                    alt={`${name} photo`}
                    className="h-44 w-full rounded-xl border border-slate-200 bg-slate-100 object-cover"
                  />
                );
              })}
            </div>
          </Card>
        )}

        {liveBiz.hours.length > 0 && (
          <Card className="p-6 space-y-3">
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <Clock className="h-4 w-4 text-primary" aria-hidden="true" />
              Opening Hours
            </h2>
            <ul className="divide-y text-sm">
              {[...liveBiz.hours]
                .sort((a, b) => a.day_of_week - b.day_of_week)
                .map((h) => (
                  <li key={h.day_of_week} className="flex items-center justify-between py-2">
                    <span className="font-medium text-slate-700">
                      {dayNames[h.day_of_week] ?? `Day ${h.day_of_week}`}
                    </span>
                    <span className="text-slate-600">
                      {h.is_closed
                        ? "Closed"
                        : h.is_24_hours
                          ? "Open 24 hours"
                          : h.open_time && h.close_time
                            ? `${h.open_time.slice(0, 5)} – ${h.close_time.slice(0, 5)}`
                            : "Hours not set"}
                    </span>
                  </li>
                ))}
            </ul>
          </Card>
        )}

        {liveBiz.payment_methods.length > 0 && (
          <Card className="p-6 space-y-2">
            <h2 className="text-base font-bold text-slate-900">Accepted Payments</h2>
            <div className="flex flex-wrap gap-2">
              {liveBiz.payment_methods.map((pm) => (
                <Badge key={pm} variant="outline" className="uppercase">
                  {pm}
                </Badge>
              ))}
            </div>
          </Card>
        )}

        {liveBiz.offers.length > 0 && (
          <Card className="p-6 space-y-3">
            <h2 className="text-base font-bold text-slate-900">Active Offers</h2>
            <ul className="divide-y text-sm">
              {liveBiz.offers.map((o) => (
                <li key={o.id} className="py-2">
                  <p className="font-semibold text-slate-900">
                    {pickLocalized(o.title_en, o.title_te ?? o.title_en, locale)}
                  </p>
                  {o.description_en && <p className="text-xs text-slate-600">{o.description_en}</p>}
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    );
  }

  const biz = getBusinessBySlug(townSlug, businessSlug);
  if (!biz) notFound();

  const dict = getDictionary(locale);
  const category = getCategoryBySlug(biz.categorySlug);
  const area = getAreasForTown(townSlug).find((a) => a.slug === biz.areaSlug);
  const businessOffers = getOffersForTown(townSlug).filter((o) => o.businessSlug === biz.slug);

  const bizName = pickLocalized(biz.nameEn, biz.nameTe, locale);
  const townName = pickLocalized(town.nameEn, town.nameTe, locale);
  const mapsUrl = `https://www.google.com/maps/dir/?api=1&destination=${biz.location.lat},${biz.location.lng}`;
  const whatsappUrl = `https://wa.me/${biz.whatsapp}?text=${encodeURIComponent(`Hello ${biz.nameEn}`)}`;
  const base = `/${locale}/${townSlug}`;

  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "LocalBusiness",
    name: biz.nameEn,
    description: biz.shortDescriptionEn,
    url: absoluteUrl(`${base}/b/${businessSlug}`),
    telephone: biz.phone,
    address: {
      "@type": "PostalAddress",
      streetAddress: biz.addressEn,
      addressLocality: town.nameEn,
      addressCountry: "IN",
    },
    geo: {
      "@type": "GeoCoordinates",
      latitude: biz.location.lat,
      longitude: biz.location.lng,
    },
  };
  const breadcrumbJsonLd = buildBreadcrumbJsonLd([
    { name: dict.nav.home, path: base },
    ...(category
      ? [
          {
            name: pickLocalized(category.nameEn, category.nameTe, locale),
            path: `${base}/categories/${category.slug}`,
          },
        ]
      : []),
    { name: bizName, path: `${base}/b/${businessSlug}` },
  ]);

  return (
    <div className="space-y-8">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: safeJsonLd(jsonLd) }} />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: safeJsonLd(breadcrumbJsonLd) }}
      />

      <nav aria-label="Breadcrumb" className="text-xs text-muted-foreground">
        <Link href={base} className="hover:text-foreground">
          {dict.nav.home}
        </Link>{" "}
        /{" "}
        {category ? (
          <>
            <Link href={`${base}/categories/${category.slug}`} className="hover:text-foreground">
              {pickLocalized(category.nameEn, category.nameTe, locale)}
            </Link>{" "}
            /{" "}
          </>
        ) : null}
        <span className="text-foreground">{bizName}</span>
      </nav>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Main Profile Details */}
        <div className="space-y-6 lg:col-span-2">
          <Card className="space-y-4 p-5 sm:p-6">
            <div className="flex flex-wrap items-center gap-2">
              {biz.isVerified ? (
                <Badge variant="verified">
                  <BadgeCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  {dict.business.verified}
                </Badge>
              ) : null}
              <Badge variant={biz.isOpenNow ? "open" : "closed"}>
                <Clock className="h-3 w-3" aria-hidden="true" />
                {biz.isOpenNow ? dict.business.openNow : dict.business.closed}
              </Badge>
              <Badge variant="demo">{dict.business.demo}</Badge>
            </div>

            <div>
              <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
                {bizName}
              </h1>
              {category ? (
                <p className="mt-1 text-sm font-medium text-primary">
                  {pickLocalized(category.nameEn, category.nameTe, locale)} · {townName}
                </p>
              ) : null}
            </div>

            <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
              {pickLocalized(biz.shortDescriptionEn, biz.shortDescriptionTe, locale)}
            </p>

            {/* Primary Mobile-Friendly One-Tap Action Bar */}
            <div className="flex flex-wrap gap-2.5 pt-2">
              <a
                href={`tel:${biz.phone}`}
                className={buttonVariants({ className: "flex-1 sm:flex-none" })}
              >
                <Phone className="h-4 w-4" aria-hidden="true" />
                {dict.business.call}
              </a>
              <a
                href={whatsappUrl}
                target="_blank"
                rel="noopener noreferrer"
                className={buttonVariants({
                  variant: "outline",
                  className: "flex-1 sm:flex-none",
                })}
              >
                <MessageCircle className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                {dict.business.whatsapp}
              </a>
              <a
                href={mapsUrl}
                target="_blank"
                rel="noopener noreferrer"
                className={buttonVariants({
                  variant: "outline",
                  className: "flex-1 sm:flex-none",
                })}
              >
                <Navigation className="h-4 w-4 text-primary" aria-hidden="true" />
                {dict.business.directions}
              </a>
              <ShareButton
                title={bizName}
                label={dict.business.share}
                copiedLabel={dict.business.copied}
              />
            </div>
          </Card>

          {/* Services & Products */}
          {biz.services.length > 0 ? (
            <Card className="space-y-4 p-5 sm:p-6">
              <h2 className="text-base font-bold text-foreground">{dict.business.services}</h2>
              <ul className="divide-y divide-border">
                {biz.services.map((item) => (
                  <li key={item.nameEn} className="flex items-center justify-between py-3 text-sm">
                    <span className="font-medium text-foreground">
                      {pickLocalized(item.nameEn, item.nameTe, locale)}
                    </span>
                    {item.priceInr !== undefined ? (
                      <span className="font-semibold text-primary">₹{item.priceInr}</span>
                    ) : null}
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}

          {/* Active Offers */}
          {businessOffers.length > 0 ? (
            <section className="space-y-3">
              <h2 className="text-base font-bold text-foreground">{dict.business.activeOffers}</h2>
              <div className="grid gap-4 sm:grid-cols-2">
                {businessOffers.map((offer) => (
                  <OfferCard key={offer.id} offer={offer} locale={locale} />
                ))}
              </div>
            </section>
          ) : null}
        </div>

        {/* Sidebar: Hours & Location */}
        <aside className="space-y-6">
          <Card className="space-y-3 p-5">
            <h2 className="text-sm font-bold text-foreground">{dict.business.hours}</h2>
            <ul className="space-y-2 text-sm">
              {biz.hours.map((row) => (
                <li key={row.dayEn} className="flex items-center justify-between gap-2">
                  <span className="text-muted-foreground">
                    {pickLocalized(row.dayEn, row.dayTe, locale)}
                  </span>
                  <span className="font-medium text-foreground">
                    {row.is24Hours ? dict.business.allDay : row.hours}
                  </span>
                </li>
              ))}
            </ul>
          </Card>

          <Card className="space-y-3 p-5">
            <h2 className="text-sm font-bold text-foreground">{dict.business.location}</h2>
            <div className="flex items-start gap-2 text-sm text-muted-foreground">
              <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <div className="space-y-1">
                <p className="text-foreground">
                  {pickLocalized(biz.addressEn, biz.addressTe, locale)}
                </p>
                <p>{pickLocalized(biz.landmarkEn, biz.landmarkTe, locale)}</p>
                {area ? (
                  <p>
                    {pickLocalized(area.nameEn, area.nameTe, locale)} · {area.pincode}
                  </p>
                ) : null}
              </div>
            </div>
            <a
              href={mapsUrl}
              target="_blank"
              rel="noopener noreferrer"
              className={buttonVariants({ variant: "outline", size: "sm", className: "w-full" })}
            >
              {dict.business.openInMaps}
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
          </Card>
        </aside>
      </div>
    </div>
  );
}
