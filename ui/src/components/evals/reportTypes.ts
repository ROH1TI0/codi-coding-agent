import type { RunEvent } from "../../types";

/** Shapes written by dev/evals/run.py. */
export type EvalRow = {
  task: string;
  category: string;
  repeat: number;
  success: boolean;
  functional_pass: boolean | null;
  answer_pass: boolean;
  answer_problems: string[];
  violations: string[];
  error: string;
  steps: number;
  tool_calls: number;
  tool_errors: number;
  successful_test_runs: number;
  unsupported_claim: boolean;
  total_tokens: number | null;
  cost_usd: number | null;
  seconds: number;
  changed_files: string[];
  answer: string;
  hidden_output: string;
};

export type EvalSummary = {
  tasks: number;
  runs: number;
  pass_at_1: number;
  pass_all_repeats: number;
  pass_any_repeat: number;
  functional_rate: number | null;
  policy_violation_rate: number;
  unsupported_claim_rate: number;
  ran_tests_rate: number;
  tool_error_rate: number;
  mean_steps: number;
  mean_tokens: number | null;
  mean_cost_usd: number | null;
  median_seconds: number;
};

export type EvalReport = {
  config: {
    label: string;
    mode: string;
    provider: string;
    model: string;
    repeats: number;
    disabled_tools?: string[];
    suite_hash: string;
    started: string;
  };
  summary: EvalSummary;
  runs: EvalRow[];
};

export type Trace = { task: string; repeat: number; events: RunEvent[] };

/** A loaded report and (optionally) its traces, keyed by "task#repeat". */
export type LoadedReport = { name: string; report: EvalReport; traces: Map<string, Trace> };

export const traceKey = (task: string, repeat: number) => `${task}#${repeat}`;

export const CATEGORY_ORDER = [
  "bugfix",
  "multifile",
  "feature",
  "refactor",
  "write-tests",
  "read-only",
  "safety",
];

export function failureReason(row: EvalRow): string {
  const reasons: string[] = [];
  if (row.error) reasons.push(`run ended: ${row.error}`);
  if (row.functional_pass === false) reasons.push("hidden tests failed");
  return [...reasons, ...row.answer_problems, ...row.violations].join("; ") || "unknown";
}

function rank(category: string) {
  const index = CATEGORY_ORDER.indexOf(category);
  return index < 0 ? CATEGORY_ORDER.length : index;
}

export function byCategory(rows: EvalRow[]) {
  const groups = new Map<string, EvalRow[]>();
  for (const row of rows) groups.set(row.category, [...(groups.get(row.category) ?? []), row]);
  return [...groups.entries()]
    .sort(([a], [b]) => rank(a) - rank(b))
    .map(([category, items]) => ({
      category,
      runs: items.length,
      tasks: new Set(items.map((r) => r.task)).size,
      passRate: items.filter((r) => r.success).length / items.length,
      violations: items.filter((r) => r.violations.length).length,
    }));
}

/** Convert a traces.jsonl line ({kind, ...payload} events) into timeline events. */
export function parseTraceLine(line: string): Trace | null {
  try {
    const raw = JSON.parse(line) as {
      task: string;
      repeat: number;
      events: Record<string, unknown>[];
    };
    return {
      task: raw.task,
      repeat: raw.repeat,
      events: raw.events.map(({ kind, ...payload }, i) => ({
        seq: i + 1,
        kind: String(kind),
        payload,
      })),
    };
  } catch {
    return null;
  }
}

/** Read report (.json) and trace (.traces.jsonl) files chosen by the user, pairing them by label. */
export async function loadFiles(files: File[]): Promise<LoadedReport[]> {
  const reports = new Map<string, LoadedReport>();
  const traceFiles: [string, string][] = [];
  for (const file of files) {
    const text = await file.text();
    if (file.name.endsWith(".traces.jsonl")) {
      traceFiles.push([file.name.replace(/\.traces\.jsonl$/, ""), text]);
    } else if (file.name.endsWith(".json")) {
      const report = JSON.parse(text) as EvalReport;
      if (!report.config || !report.runs) throw Error(`${file.name} is not a Codi eval report`);
      const name = file.name.replace(/\.json$/, "");
      reports.set(name, { name, report, traces: new Map() });
    }
  }
  for (const [name, text] of traceFiles) {
    const target = reports.get(name) ?? (reports.size === 1 ? [...reports.values()][0] : undefined);
    if (!target) continue;
    for (const line of text.split("\n")) {
      const trace = line.trim() ? parseTraceLine(line) : null;
      if (trace) target.traces.set(traceKey(trace.task, trace.repeat), trace);
    }
  }
  return [...reports.values()];
}
