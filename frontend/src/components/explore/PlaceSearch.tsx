"use client";

import { LocateFixed, Search } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";

import { NEAR_ME_FAILURES } from "@/components/welcome/NearMeChip";
import { searchPlaces, type ExplorePlace } from "@/lib/explore";
import { useNearMe } from "@/lib/nearMe/useNearMe";

// Explore's search: a plain ARIA combobox (no package) over GET /v1/places, plus the "Near me" pill.
// Near me is batch G's `useNearMe`: it asks the device only on a tap, works out the nearest town on
// the device and gives back only its name. The name goes into the box as if typed; the search sends
// that text, and nothing else, to Layover. Explore's address carries a place slug, never a position.
// Docs: https://www.w3.org/WAI/ARIA/apg/patterns/combobox/
const PRIVACY = "/privacy#near-me";
// The wait after the last key before a search is sent (agent's call): short, so typing feels live.
const TYPING_PAUSE_MS = 250;
// Shorter than this the backend answers with nothing (GET /v1/places).
const MIN_LENGTH = 2;

export function placeLabel(place: ExplorePlace): string {
  return `${place.name}, ${place.country}`;
}

export function PlaceSearch({ initial = "" }: { initial?: string }) {
  const router = useRouter();
  const [text, setText] = useState(initial);
  const [options, setOptions] = useState<ExplorePlace[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [searched, setSearched] = useState(false);
  // A search that could not be answered is not "no match": it has its own line and a way to ask again.
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const listId = useId();
  const nearMe = useNearMe();
  const latest = useRef(0);

  useEffect(() => {
    const query = text.trim();
    if (query.length < MIN_LENGTH || query === initial) {
      latest.current += 1;
      return;
    }
    const mine = ++latest.current;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      void searchPlaces(query, controller.signal).then((found) => {
        if (mine !== latest.current) return;
        setFailed(!found.ok);
        setOptions(found.ok ? found.places : []);
        setSearched(found.ok);
        setActive(-1);
        setOpen(true);
      });
    }, TYPING_PAUSE_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [text, initial, attempt]);

  function go(place: ExplorePlace) {
    setOpen(false);
    router.push(`/explore/${place.slug}`);
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown" && options.length > 0) {
      event.preventDefault();
      setOpen(true);
      setActive((value) => (value + 1) % options.length);
    } else if (event.key === "ArrowUp" && options.length > 0) {
      event.preventDefault();
      setActive((value) => (value <= 0 ? options.length - 1 : value - 1));
    } else if (event.key === "Enter") {
      const chosen = options[active] ?? (options.length === 1 ? options[0] : undefined);
      if (open && chosen) {
        event.preventDefault();
        go(chosen);
      }
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  }

  async function nearMeTap() {
    const town = await nearMe.locate();
    if (town !== null) setText(town);
  }

  const locating = nearMe.state.status === "locating";
  let line: React.ReactNode = null;
  if (locating) line = "Finding the nearest town…";
  else if (nearMe.state.status === "found") line = `Searching for ${nearMe.state.town}.`;
  else if (nearMe.state.status === "failed") line = NEAR_ME_FAILURES[nearMe.state.reason];

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-start gap-2">
        <div className="relative min-w-0 flex-1">
          <label htmlFor={`${listId}-input`} className="sr-only">
            Search any city or UK town
          </label>
          <Search
            className="text-text-secondary pointer-events-none absolute top-1/2 left-4 size-4 -translate-y-1/2"
            aria-hidden="true"
          />
          <input
            id={`${listId}-input`}
            type="text"
            role="combobox"
            aria-expanded={open && options.length > 0}
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
            autoComplete="off"
            value={text}
            placeholder="Search any city or UK town"
            onChange={(event) => {
              setText(event.target.value);
              setSearched(false);
              setFailed(false);
            }}
            onKeyDown={onKeyDown}
            className="bg-bg-secondary border-border-control text-text-primary placeholder:text-text-secondary min-h-11 w-full rounded-2xl border pr-4 pl-10 text-base"
          />
          <ul
            id={listId}
            role="listbox"
            aria-label="Places"
            hidden={!(open && options.length > 0)}
            className="bg-bg-secondary border-border-primary absolute inset-x-0 top-full z-20 mt-1 flex max-h-72 flex-col overflow-y-auto rounded-2xl border p-1 shadow-(--shadow-lg)"
          >
            {options.map((place, index) => (
              <li
                key={place.slug}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={index === active}
                onClick={() => go(place)}
                className={`flex min-h-11 cursor-pointer items-center rounded-xl px-3 text-sm ${
                  index === active ? "bg-bg-tertiary font-semibold" : "hover:bg-bg-tertiary"
                }`}
              >
                {placeLabel(place)}
              </li>
            ))}
          </ul>
        </div>
        <button
          type="button"
          aria-disabled={locating || undefined}
          onClick={() => {
            if (!locating) void nearMeTap();
          }}
          className="bg-bg-secondary border-border-control text-text-primary hover:bg-bg-tertiary inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center gap-2 rounded-2xl border px-3 text-sm font-medium sm:px-4"
        >
          <LocateFixed className="size-4 shrink-0" aria-hidden="true" />
          <span className="sr-only sm:not-sr-only">Near me</span>
        </button>
      </div>
      <p className="text-text-secondary text-sm">
        Near me checks your device location only when you tap it. Only the nearest town&apos;s name
        is used to search.{" "}
        <Link href={PRIVACY} className="text-text-primary underline underline-offset-2">
          How Near me works
        </Link>
      </p>
      {failed && text.trim().length >= MIN_LENGTH ? (
        <div role="status" className="flex flex-col items-start gap-2">
          <p className="text-status-warning text-sm font-semibold">
            Layover could not search its place list just now.
          </p>
          <button
            type="button"
            onClick={() => setAttempt((n) => n + 1)}
            className="border-border-control text-text-primary hover:bg-bg-tertiary inline-flex min-h-11 items-center rounded-full border px-5 text-sm font-medium"
          >
            Try again
          </button>
        </div>
      ) : null}
      {searched && options.length === 0 && text.trim().length >= MIN_LENGTH ? (
        <p role="status" className="text-text-secondary text-sm">
          No town or city on Layover&apos;s list matches that.
        </p>
      ) : null}
      <p role="status" className="text-text-secondary text-sm empty:sr-only">
        {line}
      </p>
    </div>
  );
}
