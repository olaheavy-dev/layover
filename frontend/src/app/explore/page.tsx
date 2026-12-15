import type { Metadata } from "next";
import Link from "next/link";

import { SiteFooter } from "@/components/layout/SiteFooter";
import { SiteHeader } from "@/components/layout/SiteHeader";

export const metadata: Metadata = { title: "Explore" };

// A placeholder until Explore is built (Page 6, #296). It describes only what is planned and claims
// nothing that exists today. The words are a draft for the owner's copy review.
export default function Explore() {
  return (
    <div className="trip:px-7 flex min-h-dvh flex-col px-4 sm:px-6">
      <SiteHeader current="explore" />
      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col items-start justify-center gap-4 py-10">
        <h1 className="font-display text-3xl font-semibold">Explore is coming soon</h1>
        <p className="text-text-secondary text-base">
          Explore will show what&apos;s on, where to eat and things to do for your trip&apos;s place
          and dates, on the map.
        </p>
        <Link
          href="/"
          className="bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover active:bg-accent-primary-active inline-flex min-h-11 items-center rounded-full px-5 text-sm font-medium"
        >
          Plan a trip
        </Link>
      </main>
      <SiteFooter className="mx-auto w-full max-w-2xl justify-start" flush />
    </div>
  );
}
