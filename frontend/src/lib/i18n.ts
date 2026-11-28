export type Locale = "en" | "te";

export const SUPPORTED_LOCALES: readonly Locale[] = ["en", "te"] as const;

export function isLocale(value: string): value is Locale {
  return value === "en" || value === "te";
}

export function pickLocalized(en: string, te: string | undefined, locale: Locale): string {
  if (locale === "te" && te && te.trim().length > 0) {
    return te;
  }
  return en;
}

const DICTIONARIES = {
  en: {
    brand: "TownPulse",
    demoBanner:
      "Demo Preview — Sample fictional listings only. Real town data is added via verification.",
    nav: {
      home: "Home",
      categories: "Categories",
      search: "Search",
      offers: "Offers",
      townLabel: "Select town",
      menuOpen: "Open menu",
      menuClose: "Close menu",
    },
    hero: {
      eyebrow: "Hyperlocal Town Discovery",
      titlePrefix: "Find trusted local places in",
      subtitle:
        "Search verified shops, clinics, restaurants, services, and institutions — call, WhatsApp, or get directions in one tap.",
      searchPlaceholder: "Search clinics, pharmacies, tiffins, electricians...",
      searchButton: "Search",
      popularSearches: "Popular:",
    },
    sections: {
      popularCategories: "Popular Categories",
      viewAllCategories: "All categories",
      popularBusinesses: "Popular Businesses",
      discoverByArea: "Discover by Area",
      localOffers: "Local Offers",
      viewAllOffers: "All offers",
      recentlyAdded: "Recently Added",
      listingsCount: "listings",
      ctaTitle: "Own a local business?",
      ctaSubtitle:
        "Get discovered by residents in your town with a free verified profile. Merchant onboarding opens in the next phase.",
      ctaButton: "Free Listing — Coming Soon",
    },
    business: {
      verified: "Verified",
      demo: "Demo",
      openNow: "Open now",
      closed: "Closed",
      call: "Call",
      whatsapp: "WhatsApp",
      directions: "Directions",
      share: "Share",
      copied: "Link copied",
      hours: "Operating Hours",
      services: "Services & Products",
      activeOffers: "Active Offers",
      location: "Location & Landmark",
      openInMaps: "Open in Google Maps",
      contactCard: "Direct Contact",
      viewProfile: "View profile",
      allDay: "Open 24 hours",
    },
    filters: {
      allAreas: "All areas",
      verifiedOnly: "Verified only",
      openNow: "Open now",
      sortBy: "Sort",
      sortRelevance: "Recommended",
      sortNewest: "Recently added",
      reset: "Reset filters",
      resultsFound: "results",
    },
    states: {
      emptyTitle: "No matching listings found",
      emptyDesc: "Try adjusting your search keywords or clearing active filters.",
      errorTitle: "Something went wrong",
      errorDesc: "We could not load this page right now. Please try again.",
      retry: "Try again",
      notFoundTitle: "Page not found",
      notFoundDesc: "The town, category, or listing you requested could not be found.",
      backHome: "Back to town home",
    },
    footer: {
      tagline: "Fast, trustworthy, bilingual local discovery built for growing towns.",
      explore: "Explore",
      towns: "Available Towns",
      language: "Language",
      copyright: "TownPulse Platform · Demo preview with fictional sample data.",
    },
  },
  te: {
    brand: "టౌన్‌పల్స్",
    demoBanner: "డెమో ప్రివ్యూ — ఇవి కేవలం నమూనా కల్పిత వివరాలు మాత్రమే.",
    nav: {
      home: "హోమ్",
      categories: "విభాగాలు",
      search: "శోధన",
      offers: "ఆఫర్లు",
      townLabel: "పట్టణాన్ని ఎంచుకోండి",
      menuOpen: "మెనూ తెరవండి",
      menuClose: "మెనూ మూసివేయండి",
    },
    hero: {
      eyebrow: "స్థానిక పట్టణ సమాచార వేదిక",
      titlePrefix: "నమ్మకమైన స్థానిక సేవలను కనుగొనండి —",
      subtitle:
        "ధృవీకరించిన దుకాణాలు, ఆసుపత్రులు, రెస్టారెంట్లు, సేవలు మరియు విద్యా సంస్థలను సులభంగా శోధించి నేరుగా సంప్రదించండి.",
      searchPlaceholder: "క్లినిక్‌లు, మెడికల్ షాపులు, టిఫిన్, ఎలక్ట్రీషియన్...",
      searchButton: "శోధించు",
      popularSearches: "ప్రముఖ శోధనలు:",
    },
    sections: {
      popularCategories: "ప్రముఖ విభాగాలు",
      viewAllCategories: "అన్ని విభాగాలు",
      popularBusinesses: "ప్రముఖ వ్యాపారాలు",
      discoverByArea: "ప్రాంతం వారీగా చూడండి",
      localOffers: "స్థానిక ఆఫర్లు",
      viewAllOffers: "అన్ని ఆఫర్లు",
      recentlyAdded: "ఇటీవల చేర్చినవి",
      listingsCount: "నమోదులు",
      ctaTitle: "మీకు స్థానిక వ్యాపారం ఉందా?",
      ctaSubtitle:
        "ఉచిత ధృవీకరించిన ప్రొఫైల్‌తో మీ పట్టణ ప్రజలకు చేరువ అవ్వండి. వ్యాపార నమోదు తదుపరి దశలో ప్రారంభమవుతుంది.",
      ctaButton: "ఉచిత నమోదు — త్వరలో",
    },
    business: {
      verified: "ధృవీకరించబడింది",
      demo: "నమూనా",
      openNow: "ఇప్పుడు తెరిచి ఉంది",
      closed: "మూసివేయబడింది",
      call: "కాల్",
      whatsapp: "వాట్సాప్",
      directions: "దిశలు",
      share: "షేర్",
      copied: "లింక్ కాపీ అయింది",
      hours: "పని వేళలు",
      services: "సేవలు & ఉత్పత్తులు",
      activeOffers: "ప్రస్తుత ఆఫర్లు",
      location: "చిరునామా & ల్యాండ్‌మార్క్",
      openInMaps: "గూగుల్ మ్యాప్స్‌లో చూడండి",
      contactCard: "నేరుగా సంప్రదించండి",
      viewProfile: "వివరాలు చూడండి",
      allDay: "24 గంటలు తెరిచి ఉంటుంది",
    },
    filters: {
      allAreas: "అన్ని ప్రాంతాలు",
      verifiedOnly: "ధృవీకరించినవి మాత్రమే",
      openNow: "ఇప్పుడు తెరిచి ఉన్నవి",
      sortBy: "క్రమం",
      sortRelevance: "సిఫార్సు చేసినవి",
      sortNewest: "ఇటీవల చేర్చినవి",
      reset: "ఫిల్టర్లు తొలగించు",
      resultsFound: "ఫలితాలు",
    },
    states: {
      emptyTitle: "సరిపోయే వివరాలు కనుగొనబడలేదు",
      emptyDesc: "దయచేసి వేరే పదాలతో శోధించండి లేదా ఫిల్టర్లను తొలగించండి.",
      errorTitle: "ఏదో పొరపాటు జరిగింది",
      errorDesc: "ఈ పేజీని లోడ్ చేయలేకపోయాము. దయచేసి మళ్ళీ ప్రయత్నించండి.",
      retry: "మళ్ళీ ప్రయత్నించండి",
      notFoundTitle: "పేజీ కనుగొనబడలేదు",
      notFoundDesc: "మీరు వెతుకుతున్న పట్టణం లేదా వ్యాపారం కనుగొనబడలేదు.",
      backHome: "హోమ్ పేజీకి వెళ్ళండి",
    },
    footer: {
      tagline: "పట్టణ ప్రజల కోసం వేగవంతమైన, నమ్మకమైన తెలుగు & ఇంగ్లీష్ స్థానిక సమాచార వేదిక.",
      explore: "అన్వేషించండి",
      towns: "అందుబాటులో ఉన్న పట్టణాలు",
      language: "భాష",
      copyright: "టౌన్‌పల్స్ · నమూనా డెమో డేటా మాత్రమే.",
    },
  },
} as const;

export type Dictionary = (typeof DICTIONARIES)["en"];

export function getDictionary(locale: Locale): Dictionary {
  return DICTIONARIES[locale] as Dictionary;
}
