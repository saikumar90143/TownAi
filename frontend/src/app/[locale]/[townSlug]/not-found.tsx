import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { DEFAULT_TOWN_SLUG } from "@/features/discovery/demo-data";

export default function TownNotFound() {
  return (
    <div className="mx-auto my-16 flex max-w-md flex-col items-center rounded-xl border border-border bg-card p-8 text-center shadow-xs">
      <p className="text-xs font-semibold tracking-wider text-primary uppercase">404</p>
      <h1 className="mt-1 text-xl font-bold text-foreground">Page not found</h1>
      <p className="mt-2 text-sm text-muted-foreground">
        The town, category, or listing you requested could not be found.
      </p>
      <Link href={`/en/${DEFAULT_TOWN_SLUG}`} className={buttonVariants({ className: "mt-6" })}>
        Back to town home
      </Link>
    </div>
  );
}
