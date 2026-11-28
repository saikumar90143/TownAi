import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";

interface PaginationProps {
  basePath: string;
  currentPage: number;
  totalPages: number;
  queryParams?: Record<string, string | undefined>;
}

function buildHref(
  basePath: string,
  page: number,
  queryParams?: Record<string, string | undefined>
): string {
  const qs = new URLSearchParams();
  if (queryParams) {
    for (const [k, v] of Object.entries(queryParams)) {
      if (v && k !== "page") qs.set(k, v);
    }
  }
  if (page > 1) qs.set("page", String(page));
  const query = qs.toString();
  return query ? `${basePath}?${query}` : basePath;
}

export function Pagination({ basePath, currentPage, totalPages, queryParams }: PaginationProps) {
  if (totalPages <= 1) return null;

  return (
    <nav aria-label="Pagination" className="flex items-center justify-center gap-2 pt-4 text-sm">
      {currentPage > 1 ? (
        <Link
          href={buildHref(basePath, currentPage - 1, queryParams)}
          rel="prev"
          className={buttonVariants({ variant: "outline", size: "sm" })}
        >
          ← Previous
        </Link>
      ) : null}
      <span className="px-3 text-xs font-medium text-muted-foreground">
        Page {currentPage} of {totalPages}
      </span>
      {currentPage < totalPages ? (
        <Link
          href={buildHref(basePath, currentPage + 1, queryParams)}
          rel="next"
          className={buttonVariants({ variant: "outline", size: "sm" })}
        >
          Next →
        </Link>
      ) : null}
    </nav>
  );
}
