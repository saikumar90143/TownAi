import { AISearchSkeleton } from "@/features/discovery/components/AISearchSkeleton";

export default function SearchLoading() {
  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <div className="h-8 w-56 animate-pulse rounded-lg bg-muted" />
        <div className="h-12 w-full animate-pulse rounded-xl bg-muted" />
      </div>
      <AISearchSkeleton />
    </div>
  );
}
