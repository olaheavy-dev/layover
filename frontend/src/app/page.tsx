import { WelcomeStudio } from "@/components/welcome/WelcomeStudio";

// The welcome screen: the studio and a live map (Page 1 review v2). The welcome question is the
// page's one h1. The first message goes to the new-trip route; a trip request opens /trip/{id} once
// its reply has finished, and a declined message stays here.
export default function Home() {
  return <WelcomeStudio />;
}
