import { arcAt, type Arc, type GeoPoint } from "./arcs";

// One flight, then the plane rests at the destination (brief and register, 29 Nov 2026: "fly once,
// then stop"). 4 s is under the 5 s limit of WCAG 2.2.2 (Pause, Stop, Hide).
export const PLANE_DURATION_MS = 4000;
// A frame every 100 ms; the map moves the plane to the frame the clock has reached.
const FRAME_MS = 100;

export type Frame = {
  atMs: number;
  position: GeoPoint;
  // Degrees clockwise from north, the way the plane faces.
  bearing: number;
};

// Degrees clockwise from north for a step in (lat, lon).
function bearingOf(step: GeoPoint, atLat: number): number {
  // A degree of longitude is shorter away from the equator.
  const east = step.lon * Math.cos(atLat * (Math.PI / 180));
  return (Math.atan2(east, step.lat) * 180) / Math.PI;
}

/**
 * The plane's frames along an arc: one pass in `PLANE_DURATION_MS`, or, when the traveller asked
 * for reduced motion, only the last frame, so the plane simply rests at the destination.
 */
export function planeFrames(arc: Arc, reducedMotion: boolean): Frame[] {
  const count = PLANE_DURATION_MS / FRAME_MS;
  const frames = Array.from({ length: count + 1 }, (_, index): Frame => {
    const { point, step } = arcAt(arc, index / count);
    return { atMs: index * FRAME_MS, position: point, bearing: bearingOf(step, point.lat) };
  });
  const last = frames[count] as Frame;
  return reducedMotion ? [{ ...last, atMs: 0 }] : frames;
}

/** True the first time an arc is asked about, so a redraw of the map never flies the plane again. */
export function shouldFly(flown: Set<string>, arcId: string): boolean {
  if (flown.has(arcId)) return false;
  flown.add(arcId);
  return true;
}
