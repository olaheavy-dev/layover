import { RecoveryStage } from "@/components/recovery/RecoveryStage";

// The notice for a visitor who has reached the limit per visitor or the cost cap. The words are the
// approved board's (docs/design/boards/screens/limit-reached.html); the spot art is Page 5 review v1.
// It states no number: the quota is not set. It is shown in the gallery only for now: the limits
// arrive in build step 7, and they wire it into `/` and `/trip/{trip_id}`.
export function LimitReached() {
  return (
    <section
      role="status"
      aria-labelledby="limit-title"
      className="bg-bg-tertiary border-border-primary rounded-card border p-5"
    >
      <RecoveryStage
        art="paused-journey"
        title="You have reached the limit for planning"
        titleAs="h3"
        titleId="limit-title"
        actions={null}
      >
        <p className="text-text-secondary text-sm">
          Layover limits how much each visitor can plan. You can plan again when the limit resets,
          later on.
        </p>
        <p className="text-sm">Your trip is still here. You can read it and share it.</p>
      </RecoveryStage>
    </section>
  );
}
