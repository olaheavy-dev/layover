import { useLayoutEffect, type RefObject } from "react";

// A box that loses its size loses its place: behind the phone's other tab, or on a page the traveller
// left, which Next keeps in a hidden Activity (this runs again when the page is back). Calls
// `restore` each time the box has a size again. An effect that moves the box as it is shown still
// wins: it changes the place it keeps. `restore` must read only refs: the first one is kept.
export function useRestoredScroll(
  scroller: RefObject<HTMLElement | null>,
  restore: (box: HTMLElement) => void,
) {
  useLayoutEffect(() => {
    const box = scroller.current;
    if (!box) return;
    let sized = false;
    const look = () => {
      const has = box.clientHeight > 0;
      if (has && !sized) restore(box);
      sized = has;
    };
    look();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(look);
    observer.observe(box);
    return () => observer.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scroller]);
}
