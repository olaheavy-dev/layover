"use client";

import { createContext, useContext } from "react";

// A place inside a widget's card, above its source footer, that the surrounding screen can fill:
// the chat puts "Add to trip" there (the approved side-answer sheet draws it inside the card).
// Outside the chat nothing fills it, so the card is unchanged.
const Slot = createContext<React.ReactNode>(null);

export const CardSlot = Slot.Provider;

// Where a card draws what the screen put in its slot. A client component, so a card drawn on the
// server (the sample trip) can hold it: the frame is a server component and cannot read context.
export function CardSlotOutlet() {
  return useContext(Slot);
}
