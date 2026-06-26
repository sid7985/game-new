import React, { useEffect, useRef, useState } from "react";
import { PaperPlaneRight, Sparkle, User, Robot } from "@phosphor-icons/react";

const SUGGESTIONS = [
  "A 3D platformer with a blue capsule player and a red enemy cube on a stone ground.",
  "A floating island with a tree, a coin, and a robot guard.",
  "A simple shooter arena: 4 barrels, 2 crates, a player capsule, and a directional sunset light.",
];

function Bubble({ msg }) {
  const isUser = msg.role === "user";
  return (
    <div
      data-testid={`chat-${msg.role}-message`}
      className={
        isUser
          ? "bg-[#27272A] p-3 rounded-md text-sm border border-[#3F3F46] text-[#FAFAFA] leading-snug"
          : "p-3 rounded-md text-sm border-l-2 border-[#00E5FF] pl-3 text-[#E4E4E7] leading-snug bg-[#00E5FF]/[0.03]"
      }
    >
      <div className="flex items-center gap-2 text-[10px] uppercase tracking-wider font-mono text-[#71717A] mb-1.5">
        {isUser ? <User size={11} weight="duotone" /> : <Robot size={11} weight="duotone" />}
        <span>{isUser ? "You" : "GameForge"}</span>
      </div>
      <div className="whitespace-pre-wrap">{msg.content}</div>
    </div>
  );
}

export default function ChatPanel({ history, onSubmit, isLoading, userAssetCount = 0 }) {
  const [text, setText] = useState("");
  const scrollerRef = useRef(null);
  const isRefining = (history?.length || 0) > 0;
  const lastMessage = (history || [])[history?.length - 1];
  const isAwaitingAnswer =
    !!lastMessage &&
    lastMessage.role === "assistant" &&
    /\?$/.test(String(lastMessage.content || "").trim());

  useEffect(() => {
    if (scrollerRef.current) {
      scrollerRef.current.scrollTop = scrollerRef.current.scrollHeight;
    }
  }, [history?.length, isLoading]);

  const handleSubmit = (e) => {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed || isLoading) return;
    setText("");
    onSubmit(trimmed);
  };

  return (
    <div className="flex flex-col h-full" data-testid="chat-panel">
      <div className="px-4 pt-4 pb-2 border-b border-[#27272A]">
        <div className="text-[11px] uppercase tracking-wider text-[#71717A] font-mono">
          AI Composer
        </div>
        <div className="text-xs text-[#A1A1AA] mt-1 flex items-center gap-1.5 flex-wrap">
          {isAwaitingAnswer ? (
            <span
              data-testid="chat-awaiting-answer-indicator"
              className="inline-flex items-center gap-1.5 text-[#FFB300]"
            >
              <span className="w-1.5 h-1.5 rounded-full bg-[#FFB300] animate-pulse" />
              Awaiting your reply
            </span>
          ) : isRefining ? (
            <span
              data-testid="chat-refinement-indicator"
              className="inline-flex items-center gap-1.5 text-[#00E5FF]"
            >
              <span className="w-1.5 h-1.5 rounded-full bg-[#00E5FF]" />
              Refining current scene
            </span>
          ) : (
            <span>Claude Sonnet · GameSceneSpec v1.1</span>
          )}
          {userAssetCount > 0 && (
            <span className="text-[#52525B]">·</span>
          )}
          {userAssetCount > 0 && (
            <span
              data-testid="chat-uploaded-count"
              className="text-[#A1A1AA] font-mono"
            >
              {userAssetCount} upload{userAssetCount === 1 ? "" : "s"}
            </span>
          )}
        </div>
      </div>

      <div
        ref={scrollerRef}
        className="flex-1 overflow-y-auto thin-scrollbar px-4 py-4 space-y-3"
      >
        {(!history || history.length === 0) && (
          <div className="space-y-3" data-testid="chat-empty-state">
            <div className="p-3 border border-dashed border-[#27272A] rounded-sm">
              <div className="flex items-center gap-2 text-[#00E5FF] text-xs font-mono mb-2">
                <Sparkle size={12} weight="fill" />
                Try one of these prompts
              </div>
              <div className="space-y-2">
                {SUGGESTIONS.map((s, i) => (
                  <button
                    key={i}
                    data-testid={`chat-suggestion-${i}`}
                    type="button"
                    onClick={() => setText(s)}
                    className="block w-full text-left text-xs text-[#A1A1AA] hover:text-[#FAFAFA] hover:bg-[#18181B] p-2 rounded-sm transition-colors border border-transparent hover:border-[#27272A]"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {(history || []).map((m, i) => (
          <Bubble key={i} msg={m} />
        ))}

        {isLoading && (
          <div
            data-testid="chat-loading"
            className="p-3 rounded-md text-sm border-l-2 border-[#00E5FF] pl-3 text-[#71717A] italic font-mono"
          >
            <span className="inline-flex items-center gap-2">
              <span className="w-1.5 h-1.5 rounded-full bg-[#00E5FF] animate-pulse" />
              composing scene…
            </span>
          </div>
        )}
      </div>

      <form
        onSubmit={handleSubmit}
        className="mx-4 mb-14 bg-[#09090B] border border-[#27272A] rounded-md p-2 flex items-center gap-2 focus-within:border-[#478CBF] transition-colors"
        data-testid="chat-form"
      >
        <textarea
          data-testid="chat-input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSubmit(e);
            }
          }}
          rows={2}
          placeholder={
            isAwaitingAnswer
              ? "Answer the question above…"
              : isRefining
                ? "Refine the scene… e.g. 'make the enemy taller'"
                : "Describe the 3D scene you want to build…"
          }
          disabled={isLoading}
          className="flex-1 bg-transparent text-sm text-[#FAFAFA] placeholder:text-[#52525B] focus:outline-none resize-none leading-snug disabled:opacity-50"
        />
        <button
          data-testid="chat-submit-button"
          type="submit"
          disabled={isLoading || !text.trim()}
          className="shrink-0 bg-[#478CBF] hover:bg-[#36729F] disabled:bg-[#27272A] disabled:text-[#52525B] text-white p-2 rounded-sm transition-colors"
          aria-label="Send prompt"
        >
          <PaperPlaneRight size={14} weight="bold" />
        </button>
      </form>
    </div>
  );
}
