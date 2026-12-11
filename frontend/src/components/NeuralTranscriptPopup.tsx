"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Check, Copy, Send, User, Volume2, X } from "lucide-react";
import type { ChatMessage } from "@/lib/schemas";

interface NeuralTranscriptPopupProps {
  isOpen: boolean;
  messages: ChatMessage[];
  username: string;
  wsConnected: boolean;
  isThinking: boolean;
  speakingMessageId: string | null;
  focusInputKey: number;
  inputText: string;
  onInputChange: (value: string) => void;
  onSubmit: (e: FormEvent) => void;
  onReplayAudio: (text: string, messageId: string) => void;
  onClose: () => void;
}

export function NeuralTranscriptPopup({
  isOpen,
  messages,
  username,
  wsConnected,
  isThinking,
  speakingMessageId,
  focusInputKey,
  inputText,
  onInputChange,
  onSubmit,
  onReplayAudio,
  onClose,
}: NeuralTranscriptPopupProps) {
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  useEffect(() => {
    if (isOpen && focusInputKey > 0) {
      const timer = setTimeout(() => {
        inputRef.current?.focus();
      }, 40);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, [isOpen, focusInputKey]);

  useEffect(() => {
    if (!isOpen) return;
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [isOpen, messages.length]);

  if (!isOpen) return null;

  async function handleCopy(text: string, messageId: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(messageId);
      setTimeout(() => {
        setCopiedId((curr) => (curr === messageId ? null : curr));
      }, 1800);
    } catch {
      // Clipboard API unavailable
    }
  }

  const visibleMessages = messages.filter(
    (m) => (m.role === "user" || m.role === "assistant") && m.content.trim().length > 0
  );

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-30 flex items-end justify-center bg-slate-950/35 px-3 pb-24 pt-20 backdrop-blur-[5px] sm:px-6 sm:pb-24"
    >
      <section
        role="dialog"
        aria-label="Neural Transcript"
        onClick={(e) => e.stopPropagation()}
        className="hud-glass-popup flex w-full max-w-2xl flex-col overflow-hidden rounded-2xl transition-all duration-200"
      >
        {/* Popup Header */}
        <header className="flex items-center justify-between border-b border-cyan-500/20 px-4 py-3 sm:px-5">
          <div className="flex items-center gap-3">
            <h2 className="font-mono text-xs font-semibold uppercase tracking-[0.2em] text-cyan-100">
              Neural Transcript
            </h2>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider ${
                wsConnected
                  ? "border-emerald-400/40 bg-emerald-500/15 text-emerald-300 shadow-[0_0_12px_rgba(16,185,129,0.25)]"
                  : "border-amber-400/40 bg-amber-500/15 text-amber-300"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  wsConnected ? "animate-pulse bg-emerald-400" : "bg-amber-400"
                }`}
              />
              {wsConnected ? "Live Sync" : "Reconnecting"}
            </span>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close Neural Transcript"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-cyan-500/15 hover:text-cyan-200"
          >
            <X className="h-4 w-4" />
          </button>
        </header>

        {/* Conversation Feed */}
        <div className="max-h-[44vh] min-h-[180px] space-y-3 overflow-y-auto px-4 py-4 sm:px-5">
          {visibleMessages.length === 0 ? (
            <div className="flex h-36 flex-col items-center justify-center text-center">
              <p className="font-mono text-xs uppercase tracking-widest text-cyan-300/70">
                Channel Ready
              </p>
              <p className="mt-1 text-xs text-slate-400">
                Speak to Jarvis anytime or type a command below.
              </p>
            </div>
          ) : (
            visibleMessages.map((msg) => {
              if (msg.role === "user") {
                return (
                  <div key={msg.message_id} className="flex justify-end">
                    <div className="max-w-[84%] rounded-2xl border border-cyan-400/35 bg-gradient-to-br from-cyan-500/20 to-sky-900/35 px-4 py-2.5 shadow-[0_6px_24px_rgba(6,182,212,0.12)] backdrop-blur-md">
                      <div className="mb-1 flex items-center justify-end gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-cyan-300">
                        <span>{username}</span>
                        <User className="h-3 w-3" />
                      </div>
                      <p className="whitespace-pre-wrap text-left text-sm leading-relaxed text-slate-100">
                        {msg.content}
                      </p>
                    </div>
                  </div>
                );
              }

              const isCopied = copiedId === msg.message_id;
              const isPlayingThis = speakingMessageId === msg.message_id;

              return (
                <div key={msg.message_id} className="flex justify-start">
                  <div className="max-w-[90%] rounded-2xl border border-cyan-500/20 border-l-2 border-l-cyan-400 bg-slate-950/75 px-4 py-3 shadow-[inset_4px_0_18px_rgba(34,211,238,0.14)] backdrop-blur-md">
                    <div className="mb-1.5 flex items-center gap-2 font-mono text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                      <span className="inline-flex h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_8px_#22d3ee]" />
                      <span>J.A.R.V.I.S.</span>
                    </div>

                    <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
                      {msg.content}
                    </p>

                    <div className="mt-2.5 flex items-center gap-2 border-t border-slate-800/80 pt-2">
                      <button
                        type="button"
                        onClick={() => onReplayAudio(msg.content, msg.message_id)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/25 bg-slate-900/80 px-2.5 py-1 font-mono text-[10px] text-cyan-200 transition hover:border-cyan-400/55 hover:bg-cyan-500/15"
                      >
                        <Volume2 className={`h-3 w-3 ${isPlayingThis ? "animate-pulse text-cyan-300" : ""}`} />
                        {isPlayingThis ? "Playing..." : "Replay Audio"}
                      </button>

                      <button
                        type="button"
                        onClick={() => {
                          void handleCopy(msg.content, msg.message_id);
                        }}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700/80 bg-slate-900/80 px-2.5 py-1 font-mono text-[10px] text-slate-300 transition hover:border-cyan-500/45 hover:text-cyan-200"
                      >
                        {isCopied ? (
                          <>
                            <Check className="h-3 w-3 text-emerald-400" />
                            <span className="text-emerald-300">Copied</span>
                          </>
                        ) : (
                          <>
                            <Copy className="h-3 w-3" />
                            <span>Copy</span>
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                </div>
              );
            })
          )}
          <div ref={endRef} />
        </div>

        {/* Integrated Glass Text Input Bar */}
        <form
          onSubmit={onSubmit}
          className="border-t border-cyan-500/20 bg-slate-950/55 p-3 sm:px-4"
        >
          <div className="flex items-center gap-2 rounded-xl border border-cyan-500/30 bg-slate-900/70 p-1.5 transition focus-within:border-cyan-400/70 focus-within:shadow-[0_0_20px_rgba(34,211,238,0.2)]">
            <input
              ref={inputRef}
              type="text"
              value={inputText}
              disabled={isThinking}
              onChange={(e) => onInputChange(e.target.value)}
              placeholder="Type a command to Jarvis..."
              className="min-w-0 flex-1 bg-transparent px-3 py-1.5 text-sm text-slate-100 placeholder-slate-500 outline-none disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={isThinking || !inputText.trim()}
              aria-label="Send command"
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-cyan-400 to-sky-400 text-slate-950 shadow-[0_0_16px_rgba(34,211,238,0.5)] transition hover:from-cyan-300 hover:to-sky-300 disabled:opacity-40"
            >
              <Send className="h-4 w-4" />
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
