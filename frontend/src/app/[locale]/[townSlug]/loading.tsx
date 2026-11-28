import { Skeleton } from "@/components/ui/card";

export default function TownLoading() {
  return (
    <div className="space-y-8" aria-busy="true" aria-label="Loading page content">
      <div className="space-y-3 rounded-2xl border border-border p-6">
        <Skeleton className="h-4 w-36" />
        <Skeleton className="h-8 w-3/4 max-w-lg" />
        <Skeleton className="h-12 w-full" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, idx) => (
          <Skeleton key={idx} className="h-40 w-full rounded-xl" />
        ))}
      </div>
    </div>
  );
}
