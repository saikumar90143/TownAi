import { DashboardShell } from "@/features/merchant/components/DashboardShell";

export default async function BusinessDashboardLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ businessId: string }>;
}) {
  const { businessId } = await params;
  return <DashboardShell businessId={businessId}>{children}</DashboardShell>;
}
