import { useEffect, useState } from "react";
import { formatSeconds, runStats } from "../lib/runInsights";
import { ACTIVE_STATUSES, type Run, type RunEvent, providers } from "../types";

function useElapsed(run: Run) {
  const active = ACTIVE_STATUSES.includes(run.status);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [active]);
  if (!active && run.active_seconds) return run.active_seconds;
  const created = run.created > 1e12 ? run.created / 1000 : run.created;
  return Math.max(0, now / 1000 - created);
}

export function RunStatsCard({ run, events }: { run: Run; events: RunEvent[] }) {
  const stats = runStats(events);
  const seconds = useElapsed(run);
  const active = ACTIVE_STATUSES.includes(run.status);
  const tokens = stats.tokens
    ? stats.tokens.toLocaleString()
    : stats.estimatedTokens
      ? `≈ ${stats.estimatedTokens.toLocaleString()} in`
      : "—";
  const rows: [string, string][] = [
    ["Model", `${providers[run.context.provider]} · ${run.context.model}`],
    ["Model calls", String(stats.steps)],
    ["Tokens", tokens],
    [
      "Tool calls",
      stats.toolErrors
        ? `${stats.toolCalls} (${stats.toolErrors} failed)`
        : String(stats.toolCalls),
    ],
    ["Test runs", stats.testRuns ? `${stats.testsPassed} of ${stats.testRuns} passed` : "None"],
    [active ? "Elapsed" : "Active time", formatSeconds(seconds)],
  ];
  if (stats.trimmed) rows.push(["Context trimmed", `${stats.trimmed}×`]);
  return (
    <section className="run-stats" aria-label="Run stats">
      <h3>Run stats</h3>
      <dl>
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {!stats.tokens && stats.estimatedTokens > 0 && (
        <p className="help">
          This provider didn't report usage, so tokens are Codi's own estimate.
        </p>
      )}
    </section>
  );
}
