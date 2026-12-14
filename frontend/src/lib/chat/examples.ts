// The example prompts on the welcome page and in the chat column: one for each main intent, and one
// for a traveller who does not know where to go (benchmark rule 9). The words are approved (welcome
// review v2); "A weekend in Edinburgh" is the UK example (decision 0022). The icon names are Lucide's.
export type ExamplePrompt = {
  text: string;
  icon: "sun" | "map-pin" | "shield-alert" | "plane";
};

export const EXAMPLE_PROMPTS: readonly ExamplePrompt[] = [
  { text: "Somewhere warm in May, not sure where", icon: "sun" },
  { text: "A weekend in Edinburgh, food and sights", icon: "map-pin" },
  { text: "Do I need a visa for Turkey?", icon: "shield-alert" },
  { text: "Cheapest flights from Bristol in March", icon: "plane" },
];
