import { Canvas } from "@/components/layout/Canvas";
import { TopBar } from "@/components/layout/TopBar";
import { Workspace } from "@/components/trip/Workspace";

// The welcome screen: the chat with an empty canvas. The welcome question is the page's one h1.
// The first message goes to the new-trip route; a trip request opens /trip/{id} once its reply
// has finished, and a declined message stays here.
export default function Home() {
  return (
    <Workspace welcome chat={{ tripId: null }} top={<TopBar action="none" />} canvas={<Canvas />} />
  );
}
