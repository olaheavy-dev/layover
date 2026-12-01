"use client";

import { createContext, useContext } from "react";

// What a widget in the chat can do: send the traveller's answer as their next message. Outside the
// chat (the widget gallery, the trip canvas) there is no provider and the widgets send nothing.
export type ChatActionsValue = {
  send: (text: string) => void;
  // True once the traveller has written after this widget, or while Layover is answering: an
  // older widget's buttons must not send an answer a second time.
  locked: boolean;
  // The traveller's next message after this widget, if any: how an older question was answered.
  answer: string | null;
  // Moves focus to the message box, for a change the traveller types (the brief's chips).
  focusComposer: () => void;
  // True for a widget a later one of the same kind replaced (an older brief): shown as a record,
  // with nothing to press.
  superseded?: boolean;
};

const Context = createContext<ChatActionsValue | null>(null);

export function ChatActions({
  value,
  children,
}: {
  value: ChatActionsValue;
  children: React.ReactNode;
}) {
  return <Context value={value}>{children}</Context>;
}

export function useChatActions(): ChatActionsValue | null {
  return useContext(Context);
}
