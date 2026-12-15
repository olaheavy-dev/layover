"use client";

import { createContext, useContext } from "react";

// A place inside a widget's card, above its source footer, that the surrounding screen can fill:
// the chat puts "Add to trip" there (the approved side-answer sheet draws it inside the card).
// Outside the chat nothing fills it, so the card is unchanged.
const Slot = createContext<React.ReactNode>(null);

export const CardSlot = Slot.Provider;

export function useCardSlot(): React.ReactNode {
  return useContext(Slot);
}
