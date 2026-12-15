import type { Metadata } from "next";

import { ExploreLanding } from "@/components/explore/ExploreLanding";

export const metadata: Metadata = { title: "Explore" };

// Explore (Page 6, #326). Choosing a place opens /explore/{place}.
export default function Explore() {
  return <ExploreLanding />;
}
