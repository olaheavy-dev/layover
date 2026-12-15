// Runs before every page request: sets the Content Security Policy (src/lib/csp.ts). The other
// security headers are static and come from next.config.ts.
import { NextResponse, type NextRequest } from "next/server";

import { connectOrigins, contentSecurityPolicy, usesNonce } from "@/lib/csp";
import { galleryEnabled, isGalleryPath } from "@/lib/gallery";
import { explorePlaceSlug, isDeadLink, workingTripId } from "@/lib/links";
import { placeIsMissing } from "@/lib/placeMissing";
import { tripIsMissing } from "@/lib/trips";

const CSP = "content-security-policy";

export async function proxy(request: NextRequest) {
  const options = {
    dev: process.env.NODE_ENV === "development",
    // Read per request, like API_BASE_URL, so one build serves every environment.
    connectSrc: connectOrigins(process.env.CSP_CONNECT_SRC),
  };
  const pathname = request.nextUrl.pathname;
  // A working trip's link works only if the backend has the trip (GET /v1/trips/{id}).
  const tripId = workingTripId(pathname);
  const missingTrip =
    tripId !== null && (await tripIsMissing(tripId, { baseUrl: process.env.API_BASE_URL }));
  // An Explore page's place must be on the backend's list (GET /v1/places/{slug}, no outside call).
  const placeSlug = explorePlaceSlug(pathname);
  const missingPlace =
    placeSlug !== null && (await placeIsMissing(placeSlug, { baseUrl: process.env.API_BASE_URL }));
  if (
    isDeadLink(pathname) ||
    missingTrip ||
    missingPlace ||
    (isGalleryPath(pathname) && !galleryEnabled())
  ) {
    // A link that does not work, an unknown place, or the gallery while it is off: show the not-found page at this
    // address, with status 404, before any streaming starts. No route has this path, so Next.js renders app/not-found.tsx.
    const response = NextResponse.rewrite(new URL("/link-not-found", request.url), { status: 404 });
    response.headers.set(CSP, contentSecurityPolicy(options));
    return response;
  }
  if (!usesNonce(request.nextUrl.pathname)) {
    const response = NextResponse.next();
    response.headers.set(CSP, contentSecurityPolicy(options));
    return response;
  }
  const nonce = btoa(crypto.randomUUID());
  const policy = contentSecurityPolicy({ ...options, nonce });
  // Next.js reads the nonce from the request's policy and puts it on every script it renders.
  const headers = new Headers(request.headers);
  headers.set(CSP, policy);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set(CSP, policy);
  return response;
}

export const config = {
  matcher: [
    {
      // Pages only: not the API proxy, build assets or prefetches (which aren't documents).
      source: "/((?!api(?:/|$)|_next/static|_next/image|favicon.ico).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
