import { Widget } from "@/components/widgets/Widget";
import type { PinnedCard } from "@/lib/trips";

// The side answers the traveller added to the trip from the chat. Each is the stored widget itself,
// not a copy, so it keeps its own source label and age.
export function PinnedCards({ cards }: { cards: PinnedCard[] }) {
  return (
    <div className="flex flex-col gap-4" data-pinned-cards>
      {cards.map((card) => (
        <Widget key={`${card.message_seq}-${card.widget_index}`} widget={card.widget} />
      ))}
    </div>
  );
}
