import { Widget } from "@/components/widgets/Widget";
import type { PinnedCard } from "@/lib/trips";

export const pinnedCardId = (seq: number, index: number) => `pinned-${seq}-${index}`;

// The side answers the traveller added to the trip from the chat. Each is the stored widget itself,
// not a copy, so it keeps its own source label and age.
export function PinnedCards({ cards }: { cards: PinnedCard[] }) {
  return (
    <div className="flex flex-col gap-4" data-pinned-cards>
      {cards.map((card) => (
        // Focusable by script only: "View" in the chat brings this card into view and focuses it.
        <div
          key={`${card.message_seq}-${card.widget_index}`}
          id={pinnedCardId(card.message_seq, card.widget_index)}
          tabIndex={-1}
          className="scroll-mt-16 focus-visible:outline-2"
        >
          <Widget widget={card.widget} />
        </div>
      ))}
    </div>
  );
}
