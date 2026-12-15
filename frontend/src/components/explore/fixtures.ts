import type { DiningVenue, ExploreResult, Sight, SourceLabelData } from "@/lib/explore";

// Hand-made test data in the contract's shape. Every name says it is a sample; none is a claim
// about a real place.
export const OSM_LIVE: SourceLabelData = {
  status: "live",
  source: "OpenStreetMap",
  source_url: "https://www.openstreetmap.org/copyright",
  date_kind: "released",
};
export const WIKIVOYAGE: SourceLabelData = {
  status: "live",
  source: "Wikivoyage",
  source_url: "https://en.wikivoyage.org/wiki/Sample_Town",
  date_kind: "released",
};
export const FSA_LIVE: SourceLabelData = {
  status: "live",
  source: "Food Standards Agency",
  source_url: "https://ratings.food.gov.uk/",
  date_kind: "released",
};
export const UNAVAILABLE: SourceLabelData = {
  status: "unavailable",
  source: "OpenStreetMap",
  date_kind: "released",
};

export function venue(over: Partial<DiningVenue> = {}): DiningVenue {
  return {
    osm_id: "node/1",
    name: "Sample Taberna",
    venue_type: "restaurant",
    position: { lat: 38.7, lon: -9.1 },
    cuisine: null,
    diet: {},
    opening_hours: null,
    opening_hours_checked: null,
    website: null,
    hygiene_status: "not_in_scheme",
    hygiene: null,
    ...over,
  };
}

export function sight(over: Partial<Sight> = {}): Sight {
  return {
    osm_id: "node/9",
    name: "Sample Castle",
    kind: "castle",
    position: { lat: 38.71, lon: -9.13 },
    wikidata: null,
    opening_hours: null,
    website: null,
    summary: null,
    summary_source: null,
    ...over,
  };
}

export function result(over: Partial<ExploreResult> = {}): ExploreResult {
  return {
    place: {
      qid: "Q597",
      name: "Lisbon",
      country: "Portugal",
      slug: "lisbon",
      position: { lat: 38.72, lon: -9.14 },
    },
    date_from: "2027-05-10",
    date_to: "2027-06-09",
    dining: {
      place: "Lisbon",
      state: "filled",
      venues: [
        venue({ cuisine: ["portuguese"] }),
        venue({ osm_id: "node/2", name: "Sample Cafe", venue_type: "cafe" }),
      ],
      sources: [OSM_LIVE],
    },
    sights: {
      place: "Lisbon",
      state: "filled",
      sights: [sight(), sight({ osm_id: "node/10", name: "Sample Museum", kind: "museum" })],
      sources: [OSM_LIVE],
    },
    events: null,
    unavailable_reason: null,
    ...over,
  };
}
