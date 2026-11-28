/**
 * Clearly labelled FICTIONAL DEMO DATA for Phase 4 UI development.
 * Do NOT add real unverified business listings here.
 * Phase 5 replaces these read helpers with live FastAPI calls.
 */

export interface DemoTown {
  slug: string;
  nameEn: string;
  nameTe: string;
  stateLabel: string;
  center: { lat: number; lng: number };
}

export interface DemoArea {
  slug: string;
  townSlug: string;
  nameEn: string;
  nameTe: string;
  pincode: string;
}

export interface DemoCategory {
  slug: string;
  nameEn: string;
  nameTe: string;
  icon: "heart-pulse" | "utensils" | "shopping-bag" | "wrench" | "graduation-cap" | "pill";
}

export interface DemoBusinessHour {
  dayEn: string;
  dayTe: string;
  hours: string;
  is24Hours?: boolean;
}

export interface DemoServiceItem {
  nameEn: string;
  nameTe: string;
  priceInr?: number;
}

export interface DemoBusiness {
  slug: string;
  townSlug: string;
  areaSlug: string;
  categorySlug: string;
  nameEn: string;
  nameTe: string;
  shortDescriptionEn: string;
  shortDescriptionTe: string;
  addressEn: string;
  addressTe: string;
  landmarkEn: string;
  landmarkTe: string;
  phone: string;
  whatsapp: string;
  location: { lat: number; lng: number };
  isVerified: boolean;
  isOpenNow: boolean;
  isPopular: boolean;
  addedDaysAgo: number;
  tags: string[];
  hours: DemoBusinessHour[];
  services: DemoServiceItem[];
  logoUrl?: string | null;
  coverUrl?: string | null;
  isLive?: boolean;
}

export interface DemoOffer {
  id: string;
  townSlug: string;
  businessSlug: string;
  categorySlug: string;
  titleEn: string;
  titleTe: string;
  descriptionEn: string;
  descriptionTe: string;
  validUntil: string;
}

export const DEFAULT_TOWN_SLUG = "sample-town-alpha";

export const DEMO_TOWNS: readonly DemoTown[] = [
  {
    slug: "sample-town-alpha",
    nameEn: "Sample Town Alpha",
    nameTe: "నమూనా పట్టణం ఆల్ఫా",
    stateLabel: "Telangana (Demo)",
    center: { lat: 17.7265, lng: 79.152 },
  },
  {
    slug: "sample-town-beta",
    nameEn: "Sample Town Beta",
    nameTe: "నమూనా పట్టణం బీటా",
    stateLabel: "Telangana (Demo)",
    center: { lat: 17.9689, lng: 79.5941 },
  },
];

export const DEMO_AREAS: readonly DemoArea[] = [
  {
    slug: "central-market",
    townSlug: "sample-town-alpha",
    nameEn: "Central Market (Demo)",
    nameTe: "సెంట్రల్ మార్కెట్ (నమూనా)",
    pincode: "500001",
  },
  {
    slug: "station-road",
    townSlug: "sample-town-alpha",
    nameEn: "Station Road (Demo)",
    nameTe: "స్టేషన్ రోడ్ (నమూనా)",
    pincode: "500002",
  },
  {
    slug: "college-nagar",
    townSlug: "sample-town-alpha",
    nameEn: "College Nagar (Demo)",
    nameTe: "కాలేజ్ నగర్ (నమూనా)",
    pincode: "500003",
  },
  {
    slug: "bus-stand-circle",
    townSlug: "sample-town-beta",
    nameEn: "Bus Stand Circle (Demo)",
    nameTe: "బస్ స్టాండ్ సర్కిల్ (నమూనా)",
    pincode: "500010",
  },
];

export const DEMO_CATEGORIES: readonly DemoCategory[] = [
  {
    slug: "healthcare",
    nameEn: "Hospitals & Clinics",
    nameTe: "ఆసుపత్రులు & క్లినిక్‌లు",
    icon: "heart-pulse",
  },
  { slug: "pharmacies", nameEn: "Medical & Pharmacies", nameTe: "మెడికల్ షాపులు", icon: "pill" },
  {
    slug: "food-dining",
    nameEn: "Restaurants & Tiffins",
    nameTe: "రెస్టారెంట్లు & టిఫిన్స్",
    icon: "utensils",
  },
  { slug: "home-services", nameEn: "Home Services", nameTe: "గృహ సేవలు", icon: "wrench" },
  { slug: "shopping", nameEn: "Local Shops", nameTe: "స్థానిక దుకాణాలు", icon: "shopping-bag" },
  { slug: "education", nameEn: "Schools & Coaching", nameTe: "విద్యా సంస్థలు", icon: "graduation-cap" },
];

const STANDARD_HOURS: DemoBusinessHour[] = [
  { dayEn: "Mon – Sat", dayTe: "సోమ – శని", hours: "09:00 AM – 09:00 PM" },
  { dayEn: "Sunday", dayTe: "ఆదివారం", hours: "10:00 AM – 02:00 PM" },
];

export const DEMO_BUSINESSES: readonly DemoBusiness[] = [
  {
    slug: "demo-community-clinic",
    townSlug: "sample-town-alpha",
    areaSlug: "station-road",
    categorySlug: "healthcare",
    nameEn: "Demo Community Care Clinic",
    nameTe: "డెమో కమ్యూనిటీ కేర్ క్లినిక్",
    shortDescriptionEn:
      "Fictional sample general medicine and pediatric consultation clinic with diagnostic lab support.",
    shortDescriptionTe: "సాధారణ వైద్యం మరియు పిల్లల వైద్య సేవలు అందించే నమూనా కల్పిత క్లినిక్.",
    addressEn: "Plot 12, Sample Station Road",
    addressTe: "ప్లాట్ 12, నమూనా స్టేషన్ రోడ్",
    landmarkEn: "Near Sample Clock Tower",
    landmarkTe: "నమూనా గడియార స్తంభం దగ్గర",
    phone: "+910000000101",
    whatsapp: "910000000101",
    location: { lat: 17.7272, lng: 79.1535 },
    isVerified: true,
    isOpenNow: true,
    isPopular: true,
    addedDaysAgo: 2,
    tags: ["clinic", "doctor", "davakhana", "hospital", "pediatric"],
    hours: [{ dayEn: "Mon – Sun", dayTe: "సోమ – ఆది", hours: "Open 24 hours", is24Hours: true }],
    services: [
      { nameEn: "General Consultation (Demo)", nameTe: "సాధారణ వైద్య పరీక్ష (నమూనా)", priceInr: 250 },
      { nameEn: "Basic Blood Panel (Demo)", nameTe: "ప్రాథమిక రక్త పరీక్ష (నమూనా)", priceInr: 450 },
    ],
  },
  {
    slug: "demo-wellness-pharmacy",
    townSlug: "sample-town-alpha",
    areaSlug: "central-market",
    categorySlug: "pharmacies",
    nameEn: "Demo 24x7 Wellness Pharmacy",
    nameTe: "డెమో 24x7 వెల్‌నెస్ మెడికల్ షాప్",
    shortDescriptionEn:
      "Fictional sample pharmacy stocking prescription medicines, surgical supplies, and home delivery.",
    shortDescriptionTe: "మందులు మరియు వైద్య సామాగ్రి అందుబాటులో ఉండే నమూనా మెడికల్ షాప్.",
    addressEn: "Shop 4, Sample Market Complex",
    addressTe: "షాప్ 4, నమూనా మార్కెట్ కాంప్లెక్స్",
    landmarkEn: "Opposite Sample Bus Depot",
    landmarkTe: "నమూనా బస్ డిపో ఎదురుగా",
    phone: "+910000000102",
    whatsapp: "910000000102",
    location: { lat: 17.7261, lng: 79.1518 },
    isVerified: true,
    isOpenNow: true,
    isPopular: true,
    addedDaysAgo: 5,
    tags: ["pharmacy", "medical", "mandula", "medicines", "24 hours"],
    hours: [{ dayEn: "Mon – Sun", dayTe: "సోమ – ఆది", hours: "Open 24 hours", is24Hours: true }],
    services: [
      { nameEn: "Prescription Medicines (Demo)", nameTe: "డాక్టర్ సూచించిన మందులు (నమూనా)" },
      { nameEn: "BP & Sugar Check (Demo)", nameTe: "బీపీ & షుగర్ పరీక్ష (నమూనా)", priceInr: 50 },
    ],
  },
  {
    slug: "demo-telangana-tiffin-house",
    townSlug: "sample-town-alpha",
    areaSlug: "central-market",
    categorySlug: "food-dining",
    nameEn: "Demo Heritage Tiffin & Meals",
    nameTe: "డెమో హెరిటేజ్ టిఫిన్ & మీల్స్",
    shortDescriptionEn:
      "Fictional sample South Indian breakfast counter and traditional vegetarian thali dining.",
    shortDescriptionTe: "సంప్రదాయ టిఫిన్ మరియు శాకాహార భోజనం అందించే నమూనా హోటల్.",
    addressEn: "Main Bazaar Line, Sample Town Alpha",
    addressTe: "మెయిన్ బజార్, నమూనా పట్టణం ఆల్ఫా",
    landmarkEn: "Beside Sample Gandhi Chowk",
    landmarkTe: "నమూనా గాంధీ చౌక్ పక్కన",
    phone: "+910000000103",
    whatsapp: "910000000103",
    location: { lat: 17.7258, lng: 79.1525 },
    isVerified: true,
    isOpenNow: true,
    isPopular: true,
    addedDaysAgo: 1,
    tags: ["tiffin", "restaurant", "meals", "idli", "dosa", "hotel"],
    hours: [{ dayEn: "Mon – Sun", dayTe: "సోమ – ఆది", hours: "06:30 AM – 10:00 PM" }],
    services: [
      { nameEn: "Morning Tiffin Combo (Demo)", nameTe: "ఉదయం టిఫిన్ కాంబో (నమూనా)", priceInr: 80 },
      { nameEn: "Full Vegetarian Meals (Demo)", nameTe: "పూర్తి శాకాహార భోజనం (నమూనా)", priceInr: 140 },
    ],
  },
  {
    slug: "demo-quickfix-electricals",
    townSlug: "sample-town-alpha",
    areaSlug: "college-nagar",
    categorySlug: "home-services",
    nameEn: "Demo QuickFix Electrical & AC Services",
    nameTe: "డెమో క్విక్‌ఫిక్స్ ఎలక్ట్రికల్ & ఏసీ సర్వీసెస్",
    shortDescriptionEn:
      "Fictional sample home wiring, inverter installation, and split-AC servicing technicians.",
    shortDescriptionTe: "ఇంటి వైరింగ్, ఇన్వర్టర్ మరియు ఏసీ రిపేర్ అందించే నమూనా సర్వీస్ సెంటర్.",
    addressEn: "2nd Cross, Sample College Nagar",
    addressTe: "2వ క్రాస్, నమూనా కాలేజ్ నగర్",
    landmarkEn: "Near Sample Degree College Gate",
    landmarkTe: "నమూనా డిగ్రీ కాలేజ్ గేట్ దగ్గర",
    phone: "+910000000104",
    whatsapp: "910000000104",
    location: { lat: 17.7291, lng: 79.1542 },
    isVerified: false,
    isOpenNow: false,
    isPopular: false,
    addedDaysAgo: 3,
    tags: ["electrician", "ac repair", "inverter", "plumber", "home service"],
    hours: STANDARD_HOURS,
    services: [
      { nameEn: "AC General Service (Demo)", nameTe: "ఏసీ జనరల్ సర్వీస్ (నమూనా)", priceInr: 499 },
      { nameEn: "Home Electrical Visit (Demo)", nameTe: "ఎలక్ట్రీషియన్ విజిట్ (నమూనా)", priceInr: 199 },
    ],
  },
  {
    slug: "demo-bright-academy",
    townSlug: "sample-town-alpha",
    areaSlug: "college-nagar",
    categorySlug: "education",
    nameEn: "Demo Bright Future Study Circle",
    nameTe: "డెమో బ్రైట్ ఫ్యూచర్ స్టడీ సర్కిల్",
    shortDescriptionEn:
      "Fictional sample competitive exam coaching, library reading room, and spoken English classes.",
    shortDescriptionTe: "పోటీ పరీక్షల కోచింగ్ మరియు రీడింగ్ రూమ్ కలిగిన నమూనా సంస్థ.",
    addressEn: "1st Floor, Sample Vidya Bhavan",
    addressTe: "మొదటి అంతస్తు, నమూనా విద్యా భవన్",
    landmarkEn: "Near Sample Junior College",
    landmarkTe: "నమూనా జూనియర్ కాలేజ్ దగ్గర",
    phone: "+910000000105",
    whatsapp: "910000000105",
    location: { lat: 17.7285, lng: 79.155 },
    isVerified: true,
    isOpenNow: true,
    isPopular: true,
    addedDaysAgo: 4,
    tags: ["coaching", "library", "education", "study hall", "tuition"],
    hours: STANDARD_HOURS,
    services: [
      {
        nameEn: "Monthly Reading Room Pass (Demo)",
        nameTe: "నెలవారీ రీడింగ్ రూమ్ పాస్ (నమూనా)",
        priceInr: 700,
      },
    ],
  },
  {
    slug: "demo-beta-supermart",
    townSlug: "sample-town-beta",
    areaSlug: "bus-stand-circle",
    categorySlug: "shopping",
    nameEn: "Demo Town Supermart",
    nameTe: "డెమో టౌన్ సూపర్‌మార్ట్",
    shortDescriptionEn:
      "Fictional sample grocery and household essentials store in Sample Town Beta.",
    shortDescriptionTe: "నమూనా పట్టణం బీటాలో కిరాణా మరియు గృహోపకరణాల నమూనా దుకాణం.",
    addressEn: "Main Road, Sample Bus Stand Circle",
    addressTe: "మెయిన్ రోడ్, నమూనా బస్ స్టాండ్ సర్కిల్",
    landmarkEn: "Near Sample Town Beta Arch",
    landmarkTe: "నమూనా పట్టణం బీటా ఆర్చ్ దగ్గర",
    phone: "+910000000201",
    whatsapp: "910000000201",
    location: { lat: 17.9695, lng: 79.595 },
    isVerified: true,
    isOpenNow: true,
    isPopular: true,
    addedDaysAgo: 1,
    tags: ["grocery", "supermarket", "kirana", "shopping"],
    hours: STANDARD_HOURS,
    services: [
      { nameEn: "Monthly Grocery Bundle (Demo)", nameTe: "నెలవారీ కిరాణా ప్యాక్ (నమూనా)", priceInr: 1999 },
    ],
  },
];

export const DEMO_OFFERS: readonly DemoOffer[] = [
  {
    id: "offer-demo-1",
    townSlug: "sample-town-alpha",
    businessSlug: "demo-community-clinic",
    categorySlug: "healthcare",
    titleEn: "20% Off Preventive Health Checkup (Demo)",
    titleTe: "ఆరోగ్య పరీక్షలపై 20% తగ్గింపు (నమూనా)",
    descriptionEn: "Fictional sample seasonal wellness checkup offer valid on weekday mornings.",
    descriptionTe: "వారపు రోజులలో ఉదయం అందుబాటులో ఉండే నమూనా ఆరోగ్య ఆఫర్.",
    validUntil: "31 Dec 2026",
  },
  {
    id: "offer-demo-2",
    townSlug: "sample-town-alpha",
    businessSlug: "demo-telangana-tiffin-house",
    categorySlug: "food-dining",
    titleEn: "Family Tiffin Combo Special (Demo)",
    titleTe: "ఫ్యామిలీ టిఫిన్ కాంబో స్పెషల్ (నమూనా)",
    descriptionEn: "Fictional sample weekend breakfast combo for families.",
    descriptionTe: "వారాంతపు ప్రత్యేక నమూనా టిఫిన్ కాంబో.",
    validUntil: "31 Dec 2026",
  },
  {
    id: "offer-demo-3",
    townSlug: "sample-town-beta",
    businessSlug: "demo-beta-supermart",
    categorySlug: "shopping",
    titleEn: "Flat ₹150 Off Monthly Essentials (Demo)",
    titleTe: "నెలవారీ సరుకులపై ₹150 తగ్గింపు (నమూనా)",
    descriptionEn: "Fictional sample discount on orders above ₹1,500.",
    descriptionTe: "₹1,500 పైబడిన కొనుగోళ్లపై నమూనా తగ్గింపు.",
    validUntil: "31 Dec 2026",
  },
];

export function getTownBySlug(slug: string): DemoTown | undefined {
  return DEMO_TOWNS.find((t) => t.slug === slug);
}

export function getAreasForTown(townSlug: string): DemoArea[] {
  return DEMO_AREAS.filter((a) => a.townSlug === townSlug);
}

export function getCategoryBySlug(slug: string): DemoCategory | undefined {
  return DEMO_CATEGORIES.find((c) => c.slug === slug);
}

export function getBusinessBySlug(
  townSlug: string,
  businessSlug: string
): DemoBusiness | undefined {
  return DEMO_BUSINESSES.find((b) => b.townSlug === townSlug && b.slug === businessSlug);
}

export function getOffersForTown(townSlug: string, categorySlug?: string): DemoOffer[] {
  return DEMO_OFFERS.filter(
    (o) => o.townSlug === townSlug && (!categorySlug || o.categorySlug === categorySlug)
  );
}

export function getCategoryCountsForTown(townSlug: string): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const biz of DEMO_BUSINESSES) {
    if (biz.townSlug === townSlug) {
      counts[biz.categorySlug] = (counts[biz.categorySlug] ?? 0) + 1;
    }
  }
  return counts;
}

export interface SearchFilters {
  q?: string;
  category?: string;
  area?: string;
  verified?: boolean;
  openNow?: boolean;
  sort?: "recommended" | "newest";
}

export function searchTownBusinesses(townSlug: string, filters: SearchFilters): DemoBusiness[] {
  const q = filters.q?.trim().toLowerCase() ?? "";
  let results = DEMO_BUSINESSES.filter((b) => {
    if (b.townSlug !== townSlug) return false;
    if (filters.category && b.categorySlug !== filters.category) return false;
    if (filters.area && b.areaSlug !== filters.area) return false;
    if (filters.verified && !b.isVerified) return false;
    if (filters.openNow && !b.isOpenNow) return false;
    if (q) {
      const haystack = [
        b.nameEn,
        b.nameTe,
        b.shortDescriptionEn,
        b.shortDescriptionTe,
        b.landmarkEn,
        ...b.tags,
      ]
        .join(" ")
        .toLowerCase();
      if (!haystack.includes(q)) return false;
    }
    return true;
  });

  if (filters.sort === "newest") {
    results = [...results].sort((a, b) => a.addedDaysAgo - b.addedDaysAgo);
  } else {
    results = [...results].sort((a, b) => Number(b.isVerified) - Number(a.isVerified));
  }
  return results;
}
