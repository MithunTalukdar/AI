"use client";

import { useState, type FormEvent } from "react";
import { Brain, Plus, Search, Trash2, X } from "lucide-react";
import { jarvisApi } from "@/lib/api";
import type { MemoryCategory, MemoryItem } from "@/lib/schemas";

interface MemoryDrawerProps {
  token: string;
  memories: MemoryItem[];
  onClose: () => void;
  onRefresh: () => Promise<void>;
}

const CATEGORIES: MemoryCategory[] = [
  "general",
  "preference",
  "personal",
  "work",
  "health",
  "project",
];

export function MemoryDrawer({ token, memories, onClose, onRefresh }: MemoryDrawerProps) {
  const [query, setQuery] = useState("");
  const [searchResults, setSearchResults] = useState<MemoryItem[] | null>(null);
  const [searchMode, setSearchMode] = useState<string | null>(null);
  const [newFact, setNewFact] = useState("");
  const [newCategory, setNewCategory] = useState<MemoryCategory>("preference");
  const [busy, setBusy] = useState(false);

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    if (!query.trim()) {
      setSearchResults(null);
      setSearchMode(null);
      return;
    }
    setBusy(true);
    try {
      const res = await jarvisApi.searchMemories(token, { query: query.trim(), limit: 8 });
      setSearchResults(res.items);
      setSearchMode(res.search_mode);
    } finally {
      setBusy(false);
    }
  }

  async function handleAdd(e: FormEvent) {
    e.preventDefault();
    if (newFact.trim().length < 2) return;
    setBusy(true);
    try {
      await jarvisApi.createMemory(token, { fact: newFact.trim(), category: newCategory });
      setNewFact("");
      setSearchResults(null);
      await onRefresh();
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(memoryId: string) {
    setBusy(true);
    try {
      await jarvisApi.deleteMemory(token, memoryId);
      if (searchResults) {
        setSearchResults(searchResults.filter((m) => m.memory_id !== memoryId));
      }
      await onRefresh();
    } finally {
      setBusy(false);
    }
  }

  const displayed = searchResults ?? memories;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm">
      <div className="flex max-h-[88vh] w-full max-w-2xl flex-col rounded-2xl border border-cyan-500/30 bg-slate-950 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Brain className="h-5 w-5 text-cyan-400" />
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                Long-Term Semantic Memory
              </h2>
              <p className="text-xs text-slate-400">
                Semantic long-term personal memory
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 overflow-y-auto p-5">
          {/* Semantic Search */}
          <form onSubmit={handleSearch} className="flex gap-2">
            <input
              type="text"
              placeholder="Semantic search (e.g., coffee preference, routine)..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
            />
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-xl bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
            >
              <Search className="h-3.5 w-3.5" />
              Search
            </button>
            {searchResults && (
              <button
                type="button"
                onClick={() => {
                  setQuery("");
                  setSearchResults(null);
                  setSearchMode(null);
                }}
                className="rounded-xl border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800"
              >
                Clear
              </button>
            )}
          </form>

          {searchMode && (
            <p className="font-mono text-[11px] text-cyan-300">
              Search engine: {searchMode}
            </p>
          )}

          {/* Add Memory */}
          <form
            onSubmit={handleAdd}
            className="flex flex-col gap-2 rounded-xl border border-slate-800 bg-slate-900/60 p-3 sm:flex-row"
          >
            <input
              type="text"
              placeholder="Store a new long-term fact for Jarvis..."
              value={newFact}
              onChange={(e) => setNewFact(e.target.value)}
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
            />
            <select
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value as MemoryCategory)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 outline-none"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
            <button
              type="submit"
              disabled={busy || newFact.trim().length < 2}
              className="inline-flex items-center justify-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-cyan-300 hover:bg-slate-700 disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Save
            </button>
          </form>

          {/* Memory List */}
          <div className="space-y-2">
            {displayed.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-500">
                No memories stored yet. Tell Jarvis your preferences in chat or add one above.
              </p>
            ) : (
              displayed.map((mem) => (
                <div
                  key={mem.memory_id}
                  className="flex items-start justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-3"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[10px] uppercase text-cyan-300">
                        {mem.category}
                      </span>
                      {typeof mem.score === "number" && (
                        <span className="font-mono text-[10px] text-emerald-300">
                          score {mem.score.toFixed(3)}
                        </span>
                      )}
                    </div>
                    <p className="mt-1.5 text-xs text-slate-200">{mem.fact}</p>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleDelete(mem.memory_id)}
                    title="Delete memory"
                    className="rounded-lg p-1.5 text-slate-500 hover:bg-rose-500/15 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
