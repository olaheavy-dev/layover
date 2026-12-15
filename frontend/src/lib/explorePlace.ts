import "server-only";

import { serverApi } from "@/lib/api/server";
import type { ExplorePlace } from "@/lib/explore";

export type PlaceLookup =
  | { kind: "place"; place: ExplorePlace }
  | { kind: "choices"; detail: string; choices: ExplorePlace[] }
  | { kind: "missing" };

/**
 * The place a slug means, from `GET /v1/places/{slug}` (Layover's own list, no outside call): the
 * place, the choices for a shared name, a country or a region, or "missing" for a 404. Any other
 * failure is an error, so the error page shows.
 */
export async function getExplorePlace(slug: string): Promise<PlaceLookup> {
  const { data, error, response } = await (
    await serverApi()
  ).GET("/v1/places/{slug}", {
    params: { path: { slug } },
  });
  if (data) return { kind: "place", place: data };
  if (response.status === 404) return { kind: "missing" };
  if (response.status === 409 && error && "choices" in error) {
    return {
      kind: "choices",
      detail: error.detail ?? "Which place do you mean?",
      choices: error.choices,
    };
  }
  throw new Error(`The place could not be read from the API (status ${response.status}).`);
}
