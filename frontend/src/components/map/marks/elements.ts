import { MARK_INK, MARK_PAPER } from "../mapConfig";

// The DOM of the marks MapLibre places as markers. All are pictures only (`aria-hidden`): the same
// facts are given as text in the trip panel. They carry `data-mark` (the place and hotel pins keep
// their own `data-pin`).
// Docs: https://maplibre.org/maplibre-gl-js/docs/API/classes/Marker/

// Lucide's `plane` icon (lucide-react 1.77.0, ISC licence), the same path the icon set draws. Its
// nose points to the north-east, so the plane is turned by the bearing minus 45 degrees.
const PLANE_PATH =
  "M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z";
export const PLANE_NOSE_DEGREES = 45;
// How far above its point the plane is drawn, so it never hides the pin it flies to.
export const PLANE_LIFT_PX = 22;

export function comparePinElement(pin: { name: string; chosen: boolean }): HTMLElement {
  const element = document.createElement("div");
  element.setAttribute("aria-hidden", "true");
  element.dataset.mark = "compare";
  element.dataset.chosen = pin.chosen ? "true" : "false";
  element.className = "size-4 rounded-full border-2 shadow-(--shadow-md)";
  // The map does not change with the theme, so neither does the ink (mapConfig.ts).
  element.style.background = MARK_PAPER;
  element.style.borderColor = MARK_INK;
  return element;
}

export function stopPinElement(number: number): HTMLElement {
  const element = document.createElement("div");
  element.setAttribute("aria-hidden", "true");
  element.dataset.mark = "stop";
  element.textContent = String(number);
  element.className =
    "flex size-6 items-center justify-center rounded-full border-2 text-xs font-semibold shadow-(--shadow-md)";
  element.style.background = MARK_INK;
  element.style.color = MARK_PAPER;
  element.style.borderColor = MARK_PAPER;
  return element;
}

export function planeElement(): HTMLElement {
  const element = document.createElement("div");
  element.setAttribute("aria-hidden", "true");
  element.dataset.mark = "plane";
  element.className =
    "flex size-8 items-center justify-center rounded-full border shadow-(--shadow-md)";
  element.style.background = MARK_PAPER;
  element.style.color = MARK_INK;
  element.style.borderColor = MARK_INK;
  element.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${PLANE_PATH}"/></svg>`;
  return element;
}
