import { FlaskConical, ListTree, MessageSquare, Plus, ShieldCheck, X } from "lucide-react";
import type { ReactNode } from "react";
import { ACTIVE_STATUSES, type Run, folderName } from "../types";

export type View = "tasks" | "evals" | "traces";

type Props = {
  runs: Run[];
  active: string;
  view: View;
  onView: (view: View) => void;
  onSelect: (id: string) => void;
  onNew: () => void;
  onClose?: () => void;
  files: ReactNode;
};

const STATUS_LABEL: Record<string, string> = {
  running: "Running",
  waiting_approval: "Needs review",
  cancelling: "Stopping",
  failed: "Failed",
  timed_out: "Timed out",
  interrupted: "Interrupted",
  cancelled: "Stopped",
  budget_exhausted: "Budget reached",
};

export function Sidebar({ runs, active, view, onView, onSelect, onNew, onClose, files }: Props) {
  return (
    <aside className="sidebar" aria-label="Navigation">
      <div className="sidebar-brand">
        <button className="wordmark" onClick={onNew} aria-label="Codi home">
          codi<span>.</span>
        </button>
        {onClose && (
          <button
            className="icon-button panel-close"
            aria-label="Close navigation"
            onClick={onClose}
          >
            <X size={16} />
          </button>
        )}
      </div>
      <button className="button secondary new-task" onClick={onNew}>
        <Plus size={14} aria-hidden="true" /> New task
      </button>

      <nav className="sidebar-nav" aria-label="Views">
        <NavItem
          icon={<MessageSquare size={14} />}
          label="Tasks"
          current={view === "tasks"}
          onClick={() => onView("tasks")}
        />
        <NavItem
          icon={<FlaskConical size={14} />}
          label="Evals"
          current={view === "evals"}
          onClick={() => onView("evals")}
        />
        <NavItem
          icon={<ListTree size={14} />}
          label="Traces"
          current={view === "traces"}
          onClick={() => onView("traces")}
        />
      </nav>

      <section className="sessions" aria-label="Sessions">
        <div className="section-head">
          <h2>Sessions</h2>
        </div>
        <div className="session-list">
          {runs.length ? (
            runs.map((run) => (
              <button
                key={run.id}
                className={"session" + (run.id === active && view === "tasks" ? " selected" : "")}
                onClick={() => onSelect(run.id)}
                title={run.prompt}
              >
                <span className={"status-dot " + run.status} aria-hidden="true" />
                <span className="session-text">
                  <span className="session-title">{run.prompt}</span>
                  <span className="session-meta">
                    {STATUS_LABEL[run.status] ?? folderName(run.context?.workspace || "")}
                    {ACTIVE_STATUSES.includes(run.status) ? "" : run.undone ? " · undone" : ""}
                  </span>
                </span>
              </button>
            ))
          ) : (
            <p className="help">Your tasks appear here.</p>
          )}
        </div>
      </section>

      {files}

      <footer className="sidebar-foot">
        <ShieldCheck size={13} aria-hidden="true" /> Edits, tests and protected files need approval
      </footer>
    </aside>
  );
}

function NavItem({
  icon,
  label,
  current,
  onClick,
}: {
  icon: ReactNode;
  label: string;
  current: boolean;
  onClick: () => void;
}) {
  return (
    <button
      className={"nav-item" + (current ? " current" : "")}
      aria-current={current ? "page" : undefined}
      onClick={onClick}
    >
      {icon}
      {label}
    </button>
  );
}
