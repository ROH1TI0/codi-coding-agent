import {
  ChevronRight,
  FileDiff,
  FilePen,
  FilePlus2,
  Lock,
  RotateCcw,
  ShieldAlert,
  TestTube2,
  X,
} from "lucide-react";
import { type FileChange, fileChanges, parseDiffStats } from "../lib/runInsights";
import type { Action, Run, RunEvent } from "../types";
import { ACTIVE_STATUSES } from "../types";
import { DiffView } from "./DiffView";
import { RunStatsCard } from "./RunStats";
import { summarizeArgs } from "./Timeline";

type Props = {
  run: Run | null;
  events: RunEvent[];
  pending: Action[] | null;
  workspaceName: string;
  modelLabel: string;
  busy: boolean;
  onDecide: (approved: boolean) => void;
  onUndo: () => void;
  onClose?: () => void;
};

/** Right-hand panel: the pending review, then every file the run changed, then run stats. */
export function ChangesPanel(props: Props) {
  const { run, events, pending, busy, onClose } = props;
  const changes = fileChanges(events, run);
  return (
    <aside className="changes-panel" aria-label="Changes and run details">
      <header className="panel-header">
        <h2>
          <FileDiff size={15} aria-hidden="true" /> Changes
        </h2>
        {onClose && (
          <button
            className="icon-button panel-close"
            aria-label="Close changes panel"
            onClick={onClose}
          >
            <X size={16} />
          </button>
        )}
      </header>
      <div className="panel-scroll">
        {pending && (
          <ReviewCard
            actions={pending}
            workspaceName={props.workspaceName}
            modelLabel={props.modelLabel}
            busy={busy}
            onDecide={props.onDecide}
          />
        )}
        {!run ? (
          <p className="panel-empty">
            Start a task. Every edit Codi proposes shows up here for review.
          </p>
        ) : (
          <ChangeList
            changes={changes}
            run={run}
            busy={busy}
            onUndo={props.onUndo}
            reviewing={!!pending}
          />
        )}
        {run && <RunStatsCard run={run} events={events} />}
      </div>
    </aside>
  );
}

function ReviewCard({
  actions,
  workspaceName,
  modelLabel,
  busy,
  onDecide,
}: {
  actions: Action[];
  workspaceName: string;
  modelLabel: string;
  busy: boolean;
  onDecide: (approved: boolean) => void;
}) {
  const sensitive = actions.some((action) => action.sensitive);
  const tests = actions.every((action) => action.name === "run_tests");
  const Icon = sensitive ? ShieldAlert : tests ? TestTube2 : FilePen;
  return (
    <section
      className={"review-card" + (sensitive ? " sensitive" : "")}
      aria-labelledby="review-title"
      id="review"
    >
      <header className="review-head">
        <Icon size={17} aria-hidden="true" />
        <div>
          <h3 id="review-title">
            {sensitive
              ? "Allow protected access once?"
              : tests
                ? "Run tests in the sandbox?"
                : "Review this change"}
          </h3>
          <p>
            {sensitive ? (
              <>
                Only this exact operation is allowed and the permission expires right after.
                Approved content may be sent to <b>{modelLabel}</b>.
              </>
            ) : tests ? (
              <>A filtered copy of {workspaceName} runs in an isolated container with no network.</>
            ) : (
              <>
                Approving writes to <b>{workspaceName}</b>. You can undo this task's changes later.
              </>
            )}
          </p>
        </div>
      </header>
      {actions.map((action, n) => (
        <div className="review-action" key={action.id || n}>
          {action.sensitive ? (
            <>
              <ul className="access-list">
                {action.access?.map((file) => (
                  <li key={file.path}>
                    <Lock size={13} aria-hidden="true" />
                    <span>
                      <b>{file.path}</b>
                      <small>{file.reason}</small>
                    </span>
                  </li>
                ))}
              </ul>
              <details className="requested-operation">
                <summary>Requested operation</summary>
                <pre>{JSON.stringify(action.args, null, 2)}</pre>
              </details>
            </>
          ) : action.diff ? (
            <DiffView path={String(action.args.path ?? "")} diff={action.diff} />
          ) : (
            <div className="review-command">
              <code>{action.name}</code> {summarizeArgs(action.name, action.args)}
            </div>
          )}
          {action.preview_error && <p className="error">{action.preview_error}</p>}
        </div>
      ))}
      <footer className="review-actions">
        <button className="button secondary" disabled={busy} onClick={() => onDecide(false)}>
          {sensitive ? "Deny" : "Reject"}
        </button>
        <button className="button primary" disabled={busy} onClick={() => onDecide(true)} autoFocus>
          {sensitive ? "Allow once" : tests ? "Run tests" : "Approve"}
        </button>
      </footer>
    </section>
  );
}

function ChangeList({
  changes,
  run,
  busy,
  onUndo,
  reviewing,
}: {
  changes: FileChange[];
  run: Run;
  busy: boolean;
  onUndo: () => void;
  reviewing: boolean;
}) {
  const active = ACTIVE_STATUSES.includes(run.status);
  if (!changes.length) {
    return reviewing ? null : (
      <p className="panel-empty">
        {active ? "No files changed yet." : "This task didn't change any files."}
      </p>
    );
  }
  return (
    <section className="change-list" aria-label="Files changed">
      <div className="change-list-head">
        <h3>
          {changes.length} file{changes.length === 1 ? "" : "s"} changed
        </h3>
        {run.undone ? (
          <span className="badge neutral">Undone</span>
        ) : (
          run.undoable &&
          !active && (
            <button className="button secondary small" disabled={busy} onClick={onUndo}>
              <RotateCcw size={13} aria-hidden="true" /> Undo all
            </button>
          )
        )}
      </div>
      {changes.map((change) => (
        <ChangeItem key={change.path} change={change} undone={!!run.undone} />
      ))}
    </section>
  );
}

function ChangeItem({ change, undone }: { change: FileChange; undone: boolean }) {
  const totals = change.diffs
    .map(parseDiffStats)
    .reduce(
      (sum, item) => ({ added: sum.added + item.added, removed: sum.removed + item.removed }),
      { added: 0, removed: 0 },
    );
  const Icon = change.created ? FilePlus2 : FilePen;
  return (
    <details className={"change-item" + (undone ? " undone" : "")}>
      <summary>
        <ChevronRight size={13} className="chevron" aria-hidden="true" />
        <Icon size={14} aria-hidden="true" />
        <span className="change-path">{change.path}</span>
        {change.diffs.length > 0 && (
          <span className="diff-stat">
            <span className="plus">+{totals.added}</span>{" "}
            <span className="minus">−{totals.removed}</span>
          </span>
        )}
      </summary>
      <div className="change-diffs">
        {change.diffs.length ? (
          change.diffs.map((diff, n) => <DiffView key={n} path={change.path} diff={diff} />)
        ) : (
          <p className="help">The diff isn't kept for private tasks.</p>
        )}
      </div>
    </details>
  );
}
