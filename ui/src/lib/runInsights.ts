import type { Run, RunEvent } from "../types";

export const MUTATIONS = ["write_file", "replace_text"];

export type FileChange = { path: string; diffs: string[]; created: boolean };

/** Files this run changed, with the diffs the user approved for each, in order. */
export function fileChanges(events: RunEvent[], run?: Run | null): FileChange[] {
  const byPath = new Map<string, FileChange>();
  let reviewed: Record<string, string> = {};
  for (const event of events) {
    if (event.kind === "approval") {
      reviewed = {};
      for (const action of event.payload.actions ?? []) {
        if (action.diff) reviewed[String(action.args.path)] = action.diff;
      }
    }
    const { name, args, error } = event.payload;
    if (event.kind === "tool" && !error && MUTATIONS.includes(name ?? "") && args?.path) {
      const path = String(args.path);
      const change = byPath.get(path) ?? { path, diffs: [], created: false };
      const diff = reviewed[path];
      if (diff) {
        change.diffs.push(diff);
        if (change.diffs.length === 1 && diff.includes("@@ -0,0 ")) change.created = true;
      }
      byPath.set(path, change);
    }
  }
  // Private runs have no event log after they finish; the run record still lists changed files.
  for (const { path, created } of run?.changes ?? []) {
    const change = byPath.get(path) ?? { path, diffs: [], created };
    change.created = created;
    byPath.set(path, change);
  }
  return [...byPath.values()];
}

export type RunStats = {
  steps: number;
  tokens: number;
  estimatedTokens: number;
  toolCalls: number;
  toolErrors: number;
  testRuns: number;
  testsPassed: number;
  trimmed: number;
};

/** Live counters derived from the event log (the backend only sends totals at the end). */
export function runStats(events: RunEvent[]): RunStats {
  const stats: RunStats = {
    steps: 0,
    tokens: 0,
    estimatedTokens: 0,
    toolCalls: 0,
    toolErrors: 0,
    testRuns: 0,
    testsPassed: 0,
    trimmed: 0,
  };
  for (const event of events) {
    const p = event.payload;
    if (event.kind === "model") {
      stats.steps++;
      stats.tokens += p.usage?.total_tokens ?? 0;
      stats.estimatedTokens += p.context?.estimated_input_tokens ?? 0;
      if (p.context?.context_trimmed) stats.trimmed++;
    }
    if (event.kind === "tool") {
      stats.toolCalls++;
      if (p.error) stats.toolErrors++;
      if (p.name === "run_tests" && !p.error) {
        stats.testRuns++;
        if (testExitCode(p.output) === 0) stats.testsPassed++;
      }
    }
  }
  return stats;
}

export function testExitCode(output?: string): number | null {
  try {
    const parsed = JSON.parse(output ?? "");
    return typeof parsed?.exit_code === "number" ? parsed.exit_code : null;
  } catch {
    return null;
  }
}

export function formatSeconds(seconds: number) {
  if (seconds < 60) return `${Math.round(seconds)} s`;
  return `${Math.floor(seconds / 60)} m ${Math.round(seconds % 60)} s`;
}

/** Count added and removed lines in a unified diff. */
export function parseDiffStats(diff: string) {
  let added = 0;
  let removed = 0;
  for (const line of diff.split("\n")) {
    if (line.startsWith("+++") || line.startsWith("---")) continue;
    if (line.startsWith("+")) added++;
    else if (line.startsWith("-")) removed++;
  }
  return { added, removed };
}
