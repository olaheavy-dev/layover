import { SampleBanner } from "@/components/layout/SampleBanner";

// The shipped "Sample trip" label (owner's answer C1) as a badge in the top-left corner of a card
// that shows sample figures, as the design has it. The card must be `relative`.
export function SampleChip() {
  return (
    <div className="absolute top-3 left-3 z-20">
      <SampleBanner />
    </div>
  );
}
