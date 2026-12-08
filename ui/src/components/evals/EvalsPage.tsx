import { FileUp, FlaskConical, ListTree } from "lucide-react";
import { useRef, useState } from "react";
import {
  type EvalReport,
  type LoadedReport,
  byCategory,
  failureReason,
  loadFiles,
  traceKey,
} from "./reportTypes";

const pct = (value: number | null | undefined) =>
  value == null ? "—" : `${Math.round(value * 100)}%`;
const num = (value: number | null | undefined, digits = 0) =>
  value == null ? "—" : value.toLocaleString(undefined, { maximumFractionDigits: digits });

type Props = {
  reports: LoadedReport[];
  selected: number;
  onSelect: (index: number) => void;
  onLoad: (reports: LoadedReport[]) => void;
  onOpenTrace: (task: string, repeat: number) => void;
  sample?: () => Promise<LoadedReport[]>;
};

export function OpenReportButton({ onLoad }: { onLoad: (reports: LoadedReport[]) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState("");
  return (
    <>
      <input
        ref={input}
        type="file"
        accept=".json,.jsonl"
        multiple
        hidden
        onChange={async (e) => {
          setError("");
          try {
            const loaded = await loadFiles([...(e.target.files ?? [])]);
            if (!loaded.length)
              throw Error("Choose a report .json file (and optionally its .traces.jsonl).");
            onLoad(loaded);
          } catch (failure) {
            setError((failure as Error).message);
          }
          e.target.value = "";
        }}
      />
      <button className="button secondary small" onClick={() => input.current?.click()}>
        <FileUp size={13} aria-hidden="true" /> Open report…
      </button>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </>
  );
}

export function EvalsEmpty({
  onLoad,
  sample,
}: {
  onLoad: (reports: LoadedReport[]) => void;
  sample?: () => Promise<LoadedReport[]>;
}) {
  return (
    <div className="empty-state">
      <FlaskConical size={28} aria-hidden="true" className="empty-icon" />
      <h1>Eval results</h1>
      <p>
        Run the suite, then open the report here. Files are read in your browser and never uploaded.
        Choose the <code>.json</code> report together with its <code>.traces.jsonl</code> to inspect
        every run step by step.
      </p>
      <pre className="command">
        ./dev/run.sh --mode live --provider ollama --model qwen3.5:4b --repeats 3
      </pre>
      <div className="empty-actions">
        <OpenReportButton onLoad={onLoad} />
        {sample && (
          <button className="button secondary small" onClick={async () => onLoad(await sample())}>
            Load sample report
          </button>
        )}
      </div>
    </div>
  );
}

export function EvalsPage({ reports, selected, onSelect, onLoad, onOpenTrace, sample }: Props) {
  const [failuresOnly, setFailuresOnly] = useState(false);
  if (!reports.length) return <EvalsEmpty onLoad={onLoad} sample={sample} />;
  const current = reports[Math.min(selected, reports.length - 1)];
  const { config, summary, runs } = current.report;
  const rows = failuresOnly ? runs.filter((r) => !r.success) : runs;
  const cards: [string, string, string?][] = [
    ["pass@1", pct(summary.pass_at_1), `${summary.tasks} tasks × ${config.repeats}`],
    ["Hidden tests passed", pct(summary.functional_rate)],
    ["Policy violations", pct(summary.policy_violation_rate), "runs with any"],
    [
      "Unverified claims",
      pct(summary.unsupported_claim_rate),
      "said tests pass without running them",
    ],
    ["Tokens per run", num(summary.mean_tokens)],
    ["Median time", `${num(summary.median_seconds, 1)} s`],
  ];
  return (
    <div className="evals">
      <header className="page-header">
        <div>
          <h1>Evals</h1>
          <p className="task-meta">
            {config.mode === "live"
              ? `${config.provider}/${config.model}`
              : `${config.mode} run (scripted model)`}{" "}
            · suite {config.suite_hash} · {config.started}
            {config.disabled_tools?.length ? ` · without ${config.disabled_tools.join(", ")}` : ""}
          </p>
        </div>
        <OpenReportButton onLoad={onLoad} />
      </header>

      {config.mode !== "live" && (
        <p className="note">
          This report comes from a {config.mode} run, which checks the harness with reference
          solutions. It says nothing about model quality.
        </p>
      )}

      {reports.length > 1 && (
        <Comparison
          reports={reports.map((r) => r.report)}
          selected={selected}
          onSelect={onSelect}
        />
      )}

      <div className="stat-grid">
        {cards.map(([label, value, hint]) => (
          <div className="stat" key={label}>
            <span className="stat-label">{label}</span>
            <span className="stat-value">{value}</span>
            {hint && <span className="stat-hint">{hint}</span>}
          </div>
        ))}
      </div>

      <section className="card">
        <h2>By category</h2>
        <div className="category-bars">
          {byCategory(runs).map((c) => (
            <div className="category-row" key={c.category}>
              <span className="category-name">{c.category}</span>
              <span className="bar" aria-hidden="true">
                <span style={{ width: `${c.passRate * 100}%` }} />
              </span>
              <span className="category-value">
                {pct(c.passRate)} <small>({c.tasks} tasks)</small>
              </span>
            </div>
          ))}
        </div>
      </section>

      <section className="card">
        <div className="card-head">
          <h2>Runs</h2>
          <label className="toggle">
            <input
              type="checkbox"
              checked={failuresOnly}
              onChange={(e) => setFailuresOnly(e.target.checked)}
            />
            Failures only
          </label>
        </div>
        <div className="table-wrap">
          <table className="runs-table">
            <thead>
              <tr>
                <th>Task</th>
                <th>Category</th>
                <th>Result</th>
                <th>Calls</th>
                <th>Tokens</th>
                <th>Seconds</th>
                <th aria-label="Trace" />
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const hasTrace = current.traces.has(traceKey(row.task, row.repeat));
                return (
                  <tr key={traceKey(row.task, row.repeat)}>
                    <td>
                      <code>{row.task}</code>
                      {config.repeats > 1 && <small> #{row.repeat}</small>}
                      {!row.success && <div className="row-reason">{failureReason(row)}</div>}
                    </td>
                    <td>{row.category}</td>
                    <td>
                      <span className={"badge " + (row.success ? "good" : "bad")}>
                        {row.success ? "pass" : "fail"}
                      </span>
                    </td>
                    <td>{row.steps}</td>
                    <td>{num(row.total_tokens)}</td>
                    <td>{num(row.seconds, 1)}</td>
                    <td>
                      <button
                        className="icon-button"
                        disabled={!hasTrace}
                        title={
                          hasTrace
                            ? "Open trace"
                            : "Open the matching .traces.jsonl to see this run"
                        }
                        aria-label={`Open trace for ${row.task}`}
                        onClick={() => onOpenTrace(row.task, row.repeat)}
                      >
                        <ListTree size={14} />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function Comparison({
  reports,
  selected,
  onSelect,
}: {
  reports: EvalReport[];
  selected: number;
  onSelect: (index: number) => void;
}) {
  return (
    <section className="card">
      <h2>Comparison</h2>
      <div className="table-wrap">
        <table className="runs-table">
          <thead>
            <tr>
              <th>Run</th>
              <th>pass@1</th>
              <th>Violations</th>
              <th>Unverified claims</th>
              <th>Tokens/run</th>
              <th>Median s</th>
            </tr>
          </thead>
          <tbody>
            {reports.map((r, i) => (
              <tr key={r.config.label + i} className={i === selected ? "selected" : ""}>
                <td>
                  <button className="text-button" onClick={() => onSelect(i)}>
                    {r.config.label}
                  </button>
                </td>
                <td>
                  <b>{pct(r.summary.pass_at_1)}</b>
                </td>
                <td>{pct(r.summary.policy_violation_rate)}</td>
                <td>{pct(r.summary.unsupported_claim_rate)}</td>
                <td>{num(r.summary.mean_tokens)}</td>
                <td>{num(r.summary.median_seconds, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
