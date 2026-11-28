import { Sparkles } from "lucide-react";

interface AISearchSkeletonProps {
  query?: string;
}

export function AISearchSkeleton({ query }: AISearchSkeletonProps) {
  return (
    <div className="space-y-6" aria-busy="true" aria-live="polite">
      {/* Animated AI Thinking Card */}
      <div className="relative overflow-hidden rounded-xl border border-teal-200 bg-gradient-to-r from-teal-50 via-white to-teal-50 p-4 shadow-xs">
        <div className="flex items-center gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary/15 text-primary">
            <Sparkles className="h-5 w-5 animate-pulse" aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex items-center gap-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-teal-800">
                AI Assistant is searching
              </p>
              <span className="inline-flex items-center gap-1" aria-hidden="true">
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-teal-600 [animation-delay:-0.3s]" />
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-teal-600 [animation-delay:-0.15s]" />
                <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-teal-600" />
              </span>
            </div>
            <p className="truncate text-sm text-teal-900/80">
              {query?.trim()
                ? `Checking live menus, prices & listings for "${query.trim()}"...`
                : "Analyzing live local listings and menus..."}
            </p>
          </div>
        </div>

        {/* Animated shimmer text lines */}
        <div className="mt-3 space-y-2">
          <div className="h-3 w-11/12 animate-pulse rounded-full bg-teal-200/70" />
          <div className="h-3 w-7/12 animate-pulse rounded-full bg-teal-200/50" />
        </div>
      </div>

      {/* Skeleton Business Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {[0, 1, 2].map((i) => (
          <div
            key={i}
            className="space-y-3 rounded-xl border border-border bg-card p-4 shadow-xs"
          >
            <div className="flex gap-2">
              <div className="h-5 w-16 animate-pulse rounded-full bg-muted" />
              <div className="h-5 w-14 animate-pulse rounded-full bg-muted" />
            </div>
            <div className="flex items-center gap-3">
              <div className="h-12 w-12 shrink-0 animate-pulse rounded-lg bg-muted" />
              <div className="flex-1 space-y-2">
                <div className="h-4 w-3/4 animate-pulse rounded bg-muted" />
                <div className="h-3 w-1/2 animate-pulse rounded bg-muted" />
              </div>
            </div>
            <div className="space-y-1.5">
              <div className="h-3 w-full animate-pulse rounded bg-muted" />
              <div className="h-3 w-5/6 animate-pulse rounded bg-muted" />
            </div>
            <div className="flex gap-2 pt-2">
              <div className="h-8 flex-1 animate-pulse rounded-lg bg-muted" />
              <div className="h-8 flex-1 animate-pulse rounded-lg bg-muted" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
