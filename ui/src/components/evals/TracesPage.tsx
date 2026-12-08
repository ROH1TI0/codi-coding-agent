import { useMemo, useState } from "react";
import { Timeline } from "../Timeline";
import { EvalsEmpty } from "./EvalsPage";
import { type LoadedReport, failureReason, traceKey } from "./reportTypes";

type Props = {
  report: LoadedReport | null;
  current: string;
  onPick: (key: string) => void;
  onLoad: (reports: LoadedReport[]) => void;
  sample?: () => Promise<LoadedReport[]>;
};

/** Step through any eval run with the same timeline used for live tasks. */
export function TracesPage({ report, current, onPick, onLoad, sample }: Props) {
  const [query, setQuery] = useState("");
  const rows = useMemo(
    () =>
      (report?.report.runs ?? []).filter(
        (row) => !query || row.task.includes(query) || row.category.includes(query),
      ),
    [report, query],
  );
  if (!report || !report.traces.size) return <EvalsEmpty onLoad={onLoad} sample={sample} />;
  const row = report.report.runs.find((r) => traceKey(r.task, r.repeat) === current) ?? rows[0];
  const trace = row ? report.traces.get(traceKey(row.task, row.repeat)) : undefined;
  return (
    <div className="traces">
      <nav className="trace-list" aria-label="Eval runs">
        <input
          type="search"
          placeholder="Filter tasks"
          aria-label="Filter tasks"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        {rows.map((r) => {
          const key = traceKey(r.task, r.repeat);
          return (
            <button
              key={key}
              className={
                "trace-item" + (row && key === traceKey(row.task, row.repeat) ? " selected" : "")
              }
              onClick={() => onPick(key)}
            >
              <span
                className={"status-dot " + (r.success ? "completed" : "failed")}
                aria-hidden="true"
              />
              <span className="session-text">
                <span className="session-title">{r.task}</span>
                <span className="session-meta">
                  {r.category}
                  {report.report.config.repeats > 1 ? ` · #${r.repeat}` : ""}
                </span>
              </span>
            </button>
          );
        })}
      </nav>
      <article className="task trace-detail">
        {row && (
          <>
            <header className="task-header">
              <div className="task-title-row">
                <h1>
                  <code>{row.task}</code>
                </h1>
                <span className={"status-pill " + (row.success ? "completed" : "failed")}>
                  {row.success ? "Passed" : "Failed"}
                </span>
              </div>
              <p className="task-meta">
                {row.category} · {row.steps} model calls · {row.tool_calls} tool calls ·{" "}
                {row.seconds.toFixed(1)} s
                {row.changed_files.length ? ` · changed ${row.changed_files.join(", ")}` : ""}
              </p>
              {!row.success && <p className="error">{failureReason(row)}</p>}
            </header>
            {trace ? (
              <Timeline events={trace.events} result={row.answer} running={false} />
            ) : (
              <p className="help">No trace for this run.</p>
            )}
            {row.answer && (
              <section className="result-card completed">
                <h2>Final answer</h2>
                <pre className="plain">{row.answer}</pre>
              </section>
            )}
            {row.hidden_output && (
              <details className="card">
                <summary>Hidden test output</summary>
                <pre className="tool-output">{row.hidden_output}</pre>
              </details>
            )}
          </>
        )}
      </article>
    </div>
  );
}
