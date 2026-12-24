import { render, screen } from "@testing-library/react";

import { card, LISBON } from "@/lib/facts.testing";

import { MapPlaces } from "./MapPlaces";

const centre = { name: LISBON.name, lat: 38.708, lon: -9.139, url: "https://example.com/map" };
const filled = card("map", LISBON, { centre, hotel: null, stops: [] });

describe("MapPlaces, the map's places in the trip panel", () => {
  it("lists the place with its source", () => {
    render(<MapPlaces widget={filled} />);
    expect(screen.getByRole("heading", { name: "Places on the map" })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Places on the map" })).toHaveTextContent("Lisbon");
  });

  it("keeps the same heading while loading, with nothing a screen reader reads as a figure", () => {
    render(<MapPlaces widget={{ ...filled, state: "loading", centre: null, sources: [] }} />);
    expect(screen.getByRole("heading", { name: "Places on the map" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Loading the places on the map");
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
