import { Trash2 } from "lucide-react";
import { ACTIVE_STATUSES, type Run, type RunEvent, providers } from "../types";
import { Markdown } from "./Markdown";
import { ErrorNote, Timeline } from "./Timeline";

export const STATUS_LABELS: Record<string, string> = {
  running: "Running",
  waiting_approval: "Needs your review",
  cancelling: "Stopping",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Stopped",
  timed_out: "Timed out",
  interrupted: "Interrupted",
  budget_exhausted: "Budget reached",
};

export function EmptyState({
  suggestions,
  onPick,
}: {
  suggestions: string[];
  onPick: (prompt: string) => void;
}) {
  return (
    <div className="empty-state">
      <h1>What should Codi work on?</h1>
      <p>
        Codi reads your project, proposes edits as diffs and runs tests in a sandbox. Nothing
        changes until you approve it.
      </p>
      <div className="suggestions">
        {suggestions.map((text) => (
          <button key={text} className="chip" onClick={() => onPick(text)}>
            {text}
          </button>
        ))}
      </div>
    </div>
  );
}

type Props = {
  run: Run | null;
  events: RunEvent[];
  onReview: () => void;
  onForget: () => void;
};

export function TaskView({ run, events, onReview, onForget }: Props) {
  const status = run?.status ?? "loading";
  const active = !!run && ACTIVE_STATUSES.includes(run.status);
  return (
    <article className="task">
      <header className="task-header">
        <div className="task-title-row">
          <h1>{run?.prompt || "Loading task…"}</h1>
          <span role="status" className={"status-pill " + status}>
            {STATUS_LABELS[status] ?? status.replaceAll("_", " ")}
          </span>
        </div>
        {run && (
          <p className="task-meta">
            {providers[run.context.provider]} · {run.context.model}
          </p>
        )}
      </header>
      <Timeline
        events={events}
        result={run?.result}
        running={status === "running"}
        waiting={status === "waiting_approval"}
        onReview={onReview}
      />
      {run?.result && (
        <section className={"result-card " + run.status}>
          <h2>{run.status === "completed" ? "Summary" : "Stopped"}</h2>
          <Markdown text={run.result} />
        </section>
      )}
      {run?.error && <ErrorNote message={run.error} />}
      {run && !active && (
        <div className="task-footer">
          <span className="help">
            {run.sensitive ? "Private task: its contents aren't saved." : ""}
          </span>
          <button className="text-button" onClick={onForget}>
            <Trash2 size={13} aria-hidden="true" /> Forget task
          </button>
        </div>
      )}
    </article>
  );
}
