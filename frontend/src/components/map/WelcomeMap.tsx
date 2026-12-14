"use client";

import { BaseMap } from "./BaseMap";
import { WELCOME_BOUNDS } from "./mapConfig";

// The welcome page's map: the UK and Europe. From 1280 px (`frame`) it can be dragged, zoomed and
// used from the keyboard (owner, 14 Dec 2026: "Draggable on desktop"); the scroll wheel zooms only
// with Ctrl or Cmd held (`cooperativeGestures`), so the page still scrolls past it. Below 1280 px
// (`preview`) it is fixed and decorative: the card beside it carries the content.
export function WelcomeMap({
  variant,
  className = "",
}: {
  variant: "frame" | "preview";
  className?: string;
}) {
  const wide = variant === "frame";
  return (
    <BaseMap
      // A new variant is a new map: the options are read once.
      key={variant}
      className={className}
      decorative={!wide}
      creditAt={wide ? "bottom" : "top"}
      label={wide ? "Map of the UK and Europe" : undefined}
      options={
        wide
          ? {
              bounds: WELCOME_BOUNDS,
              interactive: true,
              cooperativeGestures: true,
              keyboard: true,
              dragRotate: false,
              pitchWithRotate: false,
            }
          : { bounds: WELCOME_BOUNDS, interactive: false }
      }
    />
  );
}
