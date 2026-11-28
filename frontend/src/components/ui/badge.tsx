import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium",
  {
    variants: {
      variant: {
        default: "bg-secondary text-secondary-foreground",
        verified: "bg-teal-50 text-teal-800 ring-1 ring-teal-200",
        open: "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200",
        closed: "bg-rose-50 text-rose-800 ring-1 ring-rose-200",
        demo: "bg-amber-50 text-amber-800 ring-1 ring-amber-200",
        sponsored: "bg-amber-100 text-amber-900 ring-1 ring-amber-300 font-semibold",
        outline: "border border-border text-muted-foreground",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
