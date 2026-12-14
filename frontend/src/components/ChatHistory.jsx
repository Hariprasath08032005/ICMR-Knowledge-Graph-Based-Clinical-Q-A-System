import { useEffect, useRef } from "react";

import ChatMessage from "./ChatMessage";
import TypingIndicator from "./TypingIndicator";

export default function ChatHistory({
  messages,
  isRunning,
  currentStageLabel,
  activeStages,
}) {
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, isRunning]);

  return (
    <div className="mx-auto max-w-4xl space-y-4 px-4 py-6 sm:px-6">
      {messages.map((msg) => (
        <ChatMessage key={msg.id} message={msg} />
      ))}

      {isRunning && (
        <TypingIndicator
          currentStageLabel={currentStageLabel}
          stages={activeStages}
        />
      )}

      <div ref={bottomRef} />
    </div>
  );
}
