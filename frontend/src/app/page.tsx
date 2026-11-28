import { redirect } from "next/navigation";

import { fetchLiveTowns } from "@/features/discovery/api";
import { DEFAULT_TOWN_SLUG } from "@/features/discovery/demo-data";

export const dynamic = "force-dynamic";

export default async function RootPage() {
  const towns = await fetchLiveTowns();
  const targetSlug = towns[0]?.slug ?? DEFAULT_TOWN_SLUG;
  redirect(`/en/${targetSlug}`);
}
