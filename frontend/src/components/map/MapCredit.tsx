import { STATIC_MAP_CREDIT } from "./mapConfig";

// OpenFreeMap's credit as plain links, for when MapLibre's own has not drawn (loading) or never
// will (the map failed). Always readable: it sits in the map's frame, never under a card.
export function MapCredit({ className = "" }: { className?: string }) {
  const { provider, tiles, data } = STATIC_MAP_CREDIT;
  const link =
    "inline-flex min-h-11 min-w-11 items-center justify-center px-1 underline underline-offset-2";
  return (
    <p
      className={`bg-bg-secondary text-text-secondary border-border-primary rounded-full border px-3 text-xs ${className}`}
    >
      <a href={provider.href} target="_blank" rel="noreferrer" className={link}>
        {provider.text}
      </a>{" "}
      <a href={tiles.href} target="_blank" rel="noreferrer" className={link}>
        <span aria-hidden="true">© </span>
        {tiles.text}
      </a>{" "}
      Data from{" "}
      <a href={data.href} target="_blank" rel="noreferrer" className={link}>
        {data.text}
      </a>
    </p>
  );
}
