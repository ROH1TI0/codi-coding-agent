import { useEffect, useMemo, useState } from "react";
import { HttpError, type Transport } from "./api/transport";
import { ChangesPanel } from "./components/ChangesPanel";
import { Composer } from "./components/Composer";
import { ConnectionDialog } from "./components/ConnectionDialog";
import { EvalsPage } from "./components/evals/EvalsPage";
import type { LoadedReport } from "./components/evals/reportTypes";
import { TracesPage } from "./components/evals/TracesPage";
import { Sidebar, type View } from "./components/Sidebar";
import { EmptyState, TaskView } from "./components/TaskView";
import { TopBar } from "./components/TopBar";
import { WorkspaceTree } from "./components/WorkspaceTree";
import { useRunStream } from "./hooks/useRunStream";
import { ACTIVE_STATUSES, type Api, type Config, type Run, folderName, providers } from "./types";

const SUGGESTIONS = [
  "Explain this project and suggest improvements",
  "Find a bug, fix it, and add a regression test",
  "Add tests for important edge cases",
];

type Props = {
  makeTransport: (token: string) => Transport;
  demo?: boolean;
  suggestions?: string[];
  sampleReport?: () => Promise<LoadedReport[]>;
};

export function App({
  makeTransport,
  demo = false,
  suggestions = SUGGESTIONS,
  sampleReport,
}: Props) {
  const [token, setToken] = useState("");
  const [connected, setConnected] = useState(false);
  const [booting, setBooting] = useState(true);
  const transport = useMemo(() => makeTransport(token), [makeTransport, token]);

  const [waiting, setWaiting] = useState(false);

  // Opened on this computer, Codi needs no token. Keep retrying while the server starts up, and only
  // ask for a token if the server actually refuses the request (for example, opened from another address).
  useEffect(() => {
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    async function attempt() {
      try {
        const config = await transport.request<Config>("/config");
        if (disposed) return;
        setConnected(config.edition === "simple");
        setBooting(false);
      } catch (failure) {
        if (disposed) return;
        if (failure instanceof HttpError && failure.status === 401) {
          setBooting(false);
          return;
        }
        setWaiting(true);
        timer = setTimeout(attempt, 1000);
      }
    }
    void attempt();
    return () => {
      disposed = true;
      clearTimeout(timer);
    };
  }, [transport]);

  if (booting) {
    return (
      <main className="splash">{waiting ? "Waiting for Codi to start…" : "Opening Codi…"}</main>
    );
  }
  if (!connected)
    return (
      <ConnectForm
        makeTransport={makeTransport}
        onConnected={(t) => (setToken(t), setConnected(true))}
      />
    );
  return (
    <Workbench
      transport={transport}
      demo={demo}
      suggestions={suggestions}
      sampleReport={sampleReport}
    />
  );
}

function ConnectForm({
  makeTransport,
  onConnected,
}: {
  makeTransport: (token: string) => Transport;
  onConnected: (token: string) => void;
}) {
  const [entry, setEntry] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <main className="splash">
      <form
        className="connect-card"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError("");
          try {
            const config = await makeTransport(entry.trim()).request<Config>("/config");
            if (config.edition !== "simple") throw Error("Connect to a Codi backend.");
            onConnected(entry.trim());
          } catch (failure) {
            setError((failure as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <span className="wordmark">
          codi<span>.</span>
        </span>
        <h1>Connect to Codi</h1>
        <label htmlFor="token">Local access token</label>
        <input
          id="token"
          type="password"
          value={entry}
          onChange={(e) => setEntry(e.target.value)}
          required
          autoFocus
        />
        <button className="button primary" disabled={busy}>
          {busy ? "Connecting…" : "Connect"}
        </button>
        <p className="help">
          You only see this when Codi is opened from an address other than this computer. Open{" "}
          <a href="http://127.0.0.1:8001">http://127.0.0.1:8001</a> to skip it, or paste{" "}
          <code>CODI_API_TOKEN</code> from your <code>.env</code>.
        </p>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </form>
    </main>
  );
}

function Workbench({
  transport,
  demo,
  suggestions,
  sampleReport,
}: {
  transport: Transport;
  demo: boolean;
  suggestions: string[];
  sampleReport?: () => Promise<LoadedReport[]>;
}) {
  const api: Api = (path, body) => transport.request(path, body);
  const [config, setConfig] = useState<Config | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [active, setActive] = useState("");
  const [view, setView] = useState<View>("tasks");
  const [prompt, setPrompt] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [selection, setSelection] = useState<"model" | "workspace" | null>(null);
  const [navOpen, setNavOpen] = useState(false);
  const [changesOpen, setChangesOpen] = useState(false);
  const [reports, setReports] = useState<LoadedReport[]>([]);
  const [selectedReport, setSelectedReport] = useState(0);
  const [traceKey, setTraceKey] = useState("");
  const { run, events, refresh } = useRunStream(transport, active);

  useEffect(() => {
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const [list, cfg] = await Promise.all([
          transport.request<Run[]>("/runs"),
          transport.request<Config>("/config"),
        ]);
        if (disposed) return;
        setRuns(list);
        setConfig(cfg);
      } catch (failure) {
        if (!disposed) setError((failure as Error).message);
      } finally {
        if (!disposed) timer = setTimeout(poll, 1500);
      }
    }
    void poll();
    return () => {
      disposed = true;
      clearTimeout(timer);
    };
  }, [transport]);

  const waiting = run?.status === "waiting_approval";
  const pending = waiting
    ? ([...events].reverse().find((e) => e.kind === "approval")?.payload.actions ?? null)
    : null;
  useEffect(() => {
    if (waiting) setChangesOpen(true);
  }, [waiting]);

  const working = !!config?.locked || runs.some((r) => ACTIVE_STATUSES.includes(r.status));
  const needsModel = !!config && !config.model.trim();
  const needsKey = !!config && config.provider !== "ollama" && !config.has_api_key[config.provider];
  const workspace = run?.context.workspace || config?.workspace || "";

  async function act(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const start = (text: string) =>
    act(async () => {
      const created = await api<{ id: string }>("/runs", { prompt: text });
      setActive(created.id);
      setView("tasks");
      setPrompt("");
    });
  const decide = (approved: boolean) =>
    run &&
    act(async () => {
      await api(`/runs/${run.id}/approval`, { approved });
      setChangesOpen(false); // on small screens the drawer reopens by itself for the next review
    });
  const stop = () => run && act(() => api(`/runs/${run.id}/cancel`, {}));
  const undo = () =>
    run &&
    window.confirm(
      "Undo every change this task made? Files you edited since then are never overwritten.",
    ) &&
    act(async () => {
      await api(`/runs/${run.id}/undo`, {});
      refresh();
    });
  const forget = () =>
    run &&
    window.confirm("Delete this task from history? Its edits stay in place.") &&
    act(async () => {
      await api(`/runs/${run.id}/forget`, {});
      setRuns((old) => old.filter((r) => r.id !== run.id));
      setActive("");
    });
  const showView = (next: View) => {
    setView(next);
    setNavOpen(false);
    setChangesOpen(false);
  };

  const hint = needsModel
    ? "Choose a model to start."
    : needsKey
      ? `Add your ${providers[config!.provider]} API key in the model selector.`
      : working
        ? waiting
          ? "Codi is waiting for your review."
          : "Codi is working. Stop it to start something else."
        : "Edits, test runs and protected files need your approval · ⌘↵ to start";

  return (
    <div
      className={`shell view-${view}${navOpen ? " nav-open" : ""}${changesOpen ? " changes-open" : ""}`}
    >
      <Sidebar
        runs={runs}
        active={active}
        view={view}
        onView={showView}
        onSelect={(id) => {
          setActive(id);
          showView("tasks");
        }}
        onNew={() => {
          setActive("");
          showView("tasks");
        }}
        onClose={() => setNavOpen(false)}
        files={
          config && <WorkspaceTree workspace={workspace} runId={active || undefined} api={api} />
        }
      />
      <main className="main">
        <TopBar
          config={config}
          workspace={workspace}
          working={working}
          demo={demo}
          showChangesButton={view === "tasks"}
          pendingReview={waiting}
          onWorkspace={() => setSelection("workspace")}
          onModel={() => setSelection("model")}
          onMenu={() => setNavOpen(true)}
          onChanges={() => setChangesOpen(true)}
        />
        <div className="main-scroll">
          {config?.notice && <p className="note">{config.notice}</p>}
          {view === "tasks" &&
            (active ? (
              <TaskView
                run={run}
                events={events}
                onReview={() => setChangesOpen(true)}
                onForget={forget}
              />
            ) : (
              <EmptyState suggestions={suggestions} onPick={setPrompt} />
            ))}
          {view === "evals" && (
            <EvalsPage
              reports={reports}
              selected={selectedReport}
              onSelect={setSelectedReport}
              onLoad={(loaded) => {
                setReports(loaded);
                setSelectedReport(0);
              }}
              onOpenTrace={(task, repeat) => {
                setTraceKey(`${task}#${repeat}`);
                setView("traces");
              }}
              sample={sampleReport}
            />
          )}
          {view === "traces" && (
            <TracesPage
              report={reports[selectedReport] ?? null}
              current={traceKey}
              onPick={setTraceKey}
              onLoad={(loaded) => {
                setReports(loaded);
                setSelectedReport(0);
              }}
              sample={sampleReport}
            />
          )}
        </div>
        {error && (
          <div className="toast error" role="alert">
            {error}
            <button className="text-button" onClick={() => setError("")}>
              Dismiss
            </button>
          </div>
        )}
        {view === "tasks" && (
          <Composer
            value={prompt}
            onChange={setPrompt}
            onSubmit={() => void start(prompt)}
            onStop={() => void stop()}
            running={!!run && ACTIVE_STATUSES.includes(run.status)}
            disabled={working || needsModel || needsKey}
            busy={busy}
            hint={hint}
            placeholder={active ? "Describe a new task…" : "Describe a change or ask a question…"}
          />
        )}
      </main>
      {view === "tasks" && (
        <ChangesPanel
          run={active ? run : null}
          events={events}
          pending={pending}
          workspaceName={folderName(workspace)}
          modelLabel={config ? `${providers[config.provider]} / ${config.model}` : "the model"}
          busy={busy}
          onDecide={(approved) => void decide(approved)}
          onUndo={() => void undo()}
          onClose={() => setChangesOpen(false)}
        />
      )}
      {(navOpen || changesOpen) && (
        <button
          className="backdrop"
          aria-label="Close panel"
          onClick={() => {
            setNavOpen(false);
            setChangesOpen(false);
          }}
        />
      )}
      {selection && config && !demo && (
        <ConnectionDialog
          mode={selection}
          config={config}
          api={api}
          onClose={() => setSelection(null)}
          onSaved={(next) => {
            if (next.workspace !== config.workspace || next.host_project !== config.host_project)
              setActive("");
            setConfig(next);
            setSelection(null);
          }}
        />
      )}
    </div>
  );
}
