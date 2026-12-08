import {
  AlertTriangle,
  ArrowRightLeft,
  Eye,
  RotateCcw,
  ChevronRight,
  FilePen,
  FileText,
  FolderTree,
  Loader2,
  Lock,
  Search,
  TestTube2,
  Wrench,
} from "lucide-react";
import { testExitCode } from "../lib/runInsights";
import type { RunEvent } from "../types";
import { DiffView } from "./DiffView";
import { Markdown } from "./Markdown";

const TOOL_ICONS: Record<string, typeof Wrench> = {
  list_files: FolderTree,
  read_file: FileText,
  search: Search,
  write_file: FilePen,
  replace_text: FilePen,
  run_tests: TestTube2,
};

const TOOL_LABELS: Record<string, string> = {
  list_files: "List files",
  read_file: "Read",
  search: "Search",
  write_file: "Write",
  replace_text: "Edit",
  run_tests: "Run tests",
};

/** One-line, human-readable summary of a tool call's arguments. */
export function summarizeArgs(name: string, args: Record<string, unknown> = {}): string {
  if (args.protected) return "protected operation";
  const path = String(args.path ?? args.target ?? args.directory ?? ".");
  switch (name) {
    case "read_file": {
      const start = args.start_line as number | undefined;
      const end = args.end_line as number | undefined;
      return start || end ? `${path}:${start ?? 1}–${end ?? 200}` : path;
    }
    case "search":
      return `"${String(args.query ?? "")}" in ${String(args.directory ?? ".")}`;
    case "run_tests":
      return `${String(args.framework ?? "pytest")} · ${path}`;
    default:
      return path;
  }
}

type TestResult = { exit_code: number; output: string; truncated?: boolean };

function parseTestResult(output?: string): TestResult | null {
  return testExitCode(output) === null ? null : (JSON.parse(output ?? "") as TestResult);
}

function formatDuration(ms?: number) {
  if (ms === undefined) return "";
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

function ToolRow({ event, diff }: { event: RunEvent; diff?: string }) {
  const { name = "tool", args = {}, output = "", error, sensitive, duration_ms } = event.payload;
  const Icon = TOOL_ICONS[name] ?? Wrench;
  const denied = !!error && /denied/i.test(output);
  const test = name === "run_tests" && !error ? parseTestResult(output) : null;
  const status = denied
    ? { label: "denied", tone: "warn" }
    : error
      ? { label: "error", tone: "bad" }
      : test
        ? test.exit_code === 0
          ? { label: "passed", tone: "good" }
          : { label: "failed", tone: "bad" }
        : null;
  return (
    <details className={"tool-row" + (error ? " has-error" : "")}>
      <summary>
        <ChevronRight className="tool-chevron" size={14} aria-hidden="true" />
        <Icon className="tool-icon" size={15} aria-hidden="true" />
        <span className="tool-name">{TOOL_LABELS[name] ?? name}</span>
        <span className="tool-args">{summarizeArgs(name, args)}</span>
        {sensitive && <Lock size={13} className="tool-lock" aria-label="Protected" />}
        {status && <span className={"tool-badge " + status.tone}>{status.label}</span>}
        <span className="tool-time">{formatDuration(duration_ms)}</span>
      </summary>
      <div className="tool-detail">
        {diff && <DiffView path={String(args.path ?? "")} diff={diff} />}
        {test ? (
          <pre className="tool-output">
            {test.output || "(no output)"}
            {test.truncated ? "\n[output truncated]" : ""}
          </pre>
        ) : (
          !diff && <pre className="tool-output">{output || "(no output)"}</pre>
        )}
        {diff && error && <pre className="tool-output">{output}</pre>}
      </div>
    </details>
  );
}

/**
 * Renders a run's event log as a readable timeline: model messages, compact tool rows
 * (expandable for full output or the approved diff) and provider switches.
 */
export function Timeline({
  events,
  result,
  running,
  waiting = false,
  onReview,
}: {
  events: RunEvent[];
  result?: string;
  running: boolean;
  waiting?: boolean;
  onReview?: () => void;
}) {
  // Map each mutation to the diff the user reviewed, so expanded rows show what changed.
  const reviewedDiffs = new Map<number, string>();
  let pending: Record<string, string> = {};
  for (const event of events) {
    if (event.kind === "approval") {
      pending = {};
      for (const action of event.payload.actions ?? []) {
        if (action.diff) pending[String(action.args.path)] = action.diff;
      }
    } else if (event.kind === "tool" && event.payload.args?.path) {
      const diff = pending[String(event.payload.args.path)];
      if (diff && ["write_file", "replace_text"].includes(event.payload.name ?? "")) {
        reviewedDiffs.set(event.seq, diff);
      }
    }
  }

  const visible = events.filter(
    (e) =>
      e.kind === "tool" ||
      e.kind === "model_switch" ||
      e.kind === "undo" ||
      (e.kind === "model" && typeof e.payload.content === "string" && e.payload.content.trim()),
  );
  // The final model message is shown in the result card; don't print it twice.
  const lastModel = visible.map((e) => e.kind).lastIndexOf("model");
  const items = visible.filter(
    (e, index) =>
      !(index === lastModel && result && String(e.payload.content).trim() === result.trim()),
  );

  return (
    <div className="timeline">
      {items.map((event) => {
        if (event.kind === "undo") {
          return (
            <div key={event.seq} className="timeline-note">
              <RotateCcw size={13} aria-hidden="true" /> Undid changes to{" "}
              {(event.payload.files ?? []).join(", ")}
            </div>
          );
        }
        if (event.kind === "model_switch") {
          return (
            <div key={event.seq} className="timeline-note">
              <ArrowRightLeft size={13} aria-hidden="true" /> Continuing with{" "}
              {event.payload.provider} / {event.payload.model}
            </div>
          );
        }
        if (event.kind === "model") {
          return (
            <article key={event.seq} className="agent-message">
              <Markdown text={String(event.payload.content)} />
            </article>
          );
        }
        return <ToolRow key={event.seq} event={event} diff={reviewedDiffs.get(event.seq)} />;
      })}
      {waiting && (
        <div className="timeline-waiting" role="status">
          <Eye size={14} aria-hidden="true" />
          <span>Waiting for your review</span>
          {onReview && (
            <button className="text-button" onClick={onReview}>
              Open review
            </button>
          )}
        </div>
      )}
      {running && (
        <div className="timeline-working" role="status">
          <Loader2 size={14} className="spin" aria-hidden="true" /> Working…
        </div>
      )}
    </div>
  );
}

export function ErrorNote({ message }: { message: string }) {
  return (
    <p role="alert" className="error run-error">
      <AlertTriangle size={14} aria-hidden="true" /> {message}
    </p>
  );
}
