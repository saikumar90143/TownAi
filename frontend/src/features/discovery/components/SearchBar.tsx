"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { Locale } from "@/lib/i18n";

interface SearchBarProps {
  locale: Locale;
  townSlug: string;
  initialQuery?: string;
  placeholder: string;
  buttonLabel: string;
}

export function SearchBar({
  locale,
  townSlug,
  initialQuery = "",
  placeholder,
  buttonLabel,
}: SearchBarProps) {
  const router = useRouter();
  const [query, setQuery] = useState(initialQuery);

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const trimmed = query.trim();
    const params = new URLSearchParams();
    if (trimmed) params.set("q", trimmed);
    const qs = params.toString();
    router.push(`/${locale}/${townSlug}/search${qs ? `?${qs}` : ""}`);
  }

  return (
    <form
      onSubmit={handleSubmit}
      role="search"
      aria-label="Search local businesses"
      className="flex w-full flex-col gap-2 sm:flex-row"
    >
      <div className="relative flex-1">
        <Search
          className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-muted-foreground"
          aria-hidden="true"
        />
        <Input
          type="search"
          name="q"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={placeholder}
          aria-label={placeholder}
          className="min-h-12 pl-10 text-base shadow-xs"
        />
      </div>
      <Button type="submit" size="lg" className="w-full sm:w-auto">
        {buttonLabel}
      </Button>
    </form>
  );
}
