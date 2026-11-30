"use client";

import { Dna, Home, List } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV_ITEMS = [
  { href: "/", label: "Home", icon: Home, isActive: (p: string) => p === "/" },
  {
    href: "/analyses",
    label: "All Runs",
    icon: List,
    isActive: (p: string) => p.startsWith("/analyses"),
  },
];

export default function NavBar() {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-50 w-full border-b border-ghost-border bg-surface-container-lowest/80 shadow-nav backdrop-blur-xl">
      <div className="mx-auto flex h-nav w-full max-w-7xl items-center justify-between gap-gutter px-6 md:px-10">
        <Link
          href="/"
          className="inline-flex items-center gap-2 text-lg leading-6 font-bold tracking-tight text-primary transition-opacity hover:opacity-80"
        >
          <Dna aria-hidden="true" className="size-5 shrink-0 text-primary" />
          <span>Omisearch</span>
        </Link>

        <nav aria-label="Primary" className="flex items-center gap-6 md:gap-7">
          {NAV_ITEMS.map(({ href, label, icon: Icon, isActive }) => {
            const active = isActive(pathname);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={
                  active
                    ? "inline-flex items-center gap-1.5 border-b-2 border-primary px-1 py-1.5 text-base leading-5 font-bold text-primary transition-colors"
                    : "inline-flex items-center gap-1.5 border-b-2 border-transparent px-1 py-1.5 text-base leading-5 font-medium text-on-surface-variant transition-colors hover:text-on-surface"
                }
              >
                <Icon aria-hidden="true" className="size-4 shrink-0" />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
