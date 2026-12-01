import "server-only";

import { serverApi } from "@/lib/api/server";
import type { components } from "@/lib/api/schema";

export type WorkingTrip = components["schemas"]["WorkingTrip"];

/** The working trip from `GET /v1/trips/{id}`: null when the backend has no such trip (404), and
 * an error for any other failure, so the error page shows. */
export async function getWorkingTrip(tripId: string): Promise<WorkingTrip | null> {
  const { data, response } = await (
    await serverApi()
  ).GET("/v1/trips/{trip_id}", {
    params: { path: { trip_id: tripId } },
  });
  if (data) return data;
  if (response.status === 404) return null;
  throw new Error(`The trip could not be read from the API (status ${response.status}).`);
}
