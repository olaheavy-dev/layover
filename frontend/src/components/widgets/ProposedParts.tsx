import { ArrowUpRight } from "lucide-react";

import { ActionLink } from "./WidgetParts";

// A link out for the proposed widgets. ActionLink does the http(s) check, so an address that is
// missing or not http(s) gives nothing.
export function OutLink({ href, children }: { href?: string | null; children: React.ReactNode }) {
  return (
    <ActionLink href={href} icon={<ArrowUpRight className="size-4" aria-hidden="true" />}>
      {children}
    </ActionLink>
  );
}
