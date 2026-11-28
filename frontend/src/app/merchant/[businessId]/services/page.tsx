import { CatalogItemsManager } from "@/features/merchant/components/CatalogItemsManager";

export default async function ServicesPage({
  params,
}: {
  params: Promise<{ businessId: string }>;
}) {
  const { businessId } = await params;
  return <CatalogItemsManager businessId={businessId} itemType="service" heading="Services" />;
}
