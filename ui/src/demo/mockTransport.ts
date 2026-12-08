import type { Transport } from "../api/transport";
import type { Config, Run, RunEvent } from "../types";
import recording from "./recording.json";

/**
 * A fake backend for the public demo. It replays runs recorded from the real Codi backend
 * (scripted model, real tools, real sandbox test output). Approvals pause the replay exactly like
 * the real app. Nothing touches a file system and no code runs.
 */

type Scenario = (typeof recording.scenarios)[number];
type TreePage = {
  directory: string;
  entries: { name: string; path: string; kind: string; protected: boolean; reason: string }[];
};
type DemoRun = {
  row: Run;
  events: RunEvent[];
  scenario: Scenario;
  next: number;
  timer?: ReturnType<typeof setTimeout>;
};

export const DEMO_PROMPTS = recording.scenarios.map((s) => s.prompt);
const KEYWORDS: [RegExp, string][] = [
  [/divid|zero|crash|regression/i, "fix-divide"],
  [/explain|how does|how the|evaluat|parse/i, "explain"],
  [/\.env|debug|secret|protected|config/i, "protected"],
];

const wait = (kind: string) => (kind === "model" ? 1100 : kind === "tool" ? 650 : 250);

export function demoTransport(): Transport {
  const runs = new Map<string, DemoRun>();
  let applied = false; // whether the recorded fix (and its new test file) is currently in the demo project

  const config = (): Config => ({
    ...(recording.config as unknown as Config),
    host_project: "demo/Calculator",
    desktop_available: false,
    notice: "",
    locked: [...runs.values()].some((r) =>
      ["running", "waiting_approval", "cancelling"].includes(r.row.status),
    ),
  });

  function push(run: DemoRun, kind: string, payload: RunEvent["payload"]) {
    run.events.push({ seq: run.events.length + 1, kind, payload });
  }

  function finish(run: DemoRun, status: string, result: string) {
    const created = run.row.created;
    Object.assign(run.row, { status, result, active_seconds: Date.now() / 1000 - created });
    if (run.scenario.id === "fix-divide" && status === "completed" && run.row.changes?.length) {
      applied = true;
      run.row.undoable = true;
    }
  }

  function step(run: DemoRun) {
    const recorded = run.scenario.events as RunEvent[];
    if (run.row.status === "cancelling") return finish(run, "cancelled", "Stopped by user");
    if (run.next >= recorded.length) {
      return finish(run, "completed", run.scenario.run.result);
    }
    const event = recorded[run.next++];
    if (event.kind === "metrics" || event.kind === "privacy") return step(run);
    push(run, event.kind, event.payload);
    if (event.kind === "approval") {
      run.row.status = "waiting_approval";
      return;
    }
    if (
      event.kind === "tool" &&
      ["write_file", "replace_text"].includes(event.payload.name ?? "")
    ) {
      const path = String(event.payload.args?.path);
      run.row.changes = [
        ...(run.row.changes ?? []),
        { path, created: path === "test_division.py" },
      ];
    }
    run.timer = setTimeout(() => step(run), wait(recorded[run.next]?.kind ?? "model"));
  }

  function start(prompt: string): string {
    const match = KEYWORDS.find(([pattern]) => pattern.test(prompt));
    const scenario = recording.scenarios.find((s) => s.prompt === prompt || s.id === match?.[1]);
    if (!scenario) {
      throw Error(
        "This demo replays three recorded tasks. Pick one of the suggestions to see it run.",
      );
    }
    if (scenario.id === "fix-divide" && applied) {
      throw Error(
        "The recorded fix is already applied. Undo it from the Changes panel to replay it.",
      );
    }
    const id = Math.random().toString(16).slice(2).padEnd(32, "0");
    const row: Run = {
      ...(scenario.run as unknown as Run),
      id,
      prompt: scenario.prompt,
      status: "running",
      result: "",
      error: "",
      created: Date.now() / 1000,
      active_seconds: 0,
      changes: [],
      undoable: false,
      undone: false,
    };
    const run: DemoRun = { row, events: [], scenario, next: 0 };
    runs.set(id, run);
    run.timer = setTimeout(() => step(run), 500);
    return id;
  }

  function decide(run: DemoRun, approved: boolean) {
    if (run.row.status !== "waiting_approval") throw Error("Task is not waiting for approval");
    run.row.status = "running";
    if (approved) {
      run.timer = setTimeout(() => step(run), 400);
      return;
    }
    const action = [...run.events].reverse().find((e) => e.kind === "approval")?.payload
      .actions?.[0];
    push(run, "tool", {
      name: action?.name,
      args: action?.sensitive ? { protected: true } : action?.args,
      output: "PermissionError: User denied this action. Do not retry.",
      error: true,
      duration_ms: 1,
    });
    const answer = action?.sensitive
      ? "You declined access, so I didn't read the file. Nothing else was changed."
      : "Stopped here because you rejected the change. In a live session Codi would try another approach or ask what you'd prefer.";
    run.timer = setTimeout(() => {
      push(run, "model", { content: answer });
      finish(run, "completed", answer);
    }, 700);
  }

  function tree(directory: string): TreePage {
    const pages = recording as unknown as { tree_before: Record<string, TreePage> };
    const after = (recording.scenarios[0] as unknown as { tree_after: Record<string, TreePage> })
      .tree_after;
    const page = (applied ? after : pages.tree_before)[directory];
    if (!page) throw Error("Folder is unavailable");
    return page;
  }

  const get = (id: string) => {
    const run = runs.get(id);
    if (!run) throw Error("Run not found");
    return run;
  };

  async function request<T>(path: string, body?: unknown): Promise<T> {
    await new Promise((resolve) => setTimeout(resolve, 40));
    const url = new URL(path, "http://demo");
    const parts = url.pathname.split("/").filter(Boolean);
    const json = (value: unknown) => structuredClone(value) as T;
    if (path === "/config" && body === undefined) return json(config());
    if (path === "/runs" && body === undefined) {
      return json([...runs.values()].map((r) => r.row).sort((a, b) => b.created - a.created));
    }
    if (path === "/runs") return json({ id: start(String((body as { prompt: string }).prompt)) });
    if (parts[0] === "tree") return json(tree(url.searchParams.get("directory") ?? "."));
    if (parts[0] === "runs" && parts[1]) {
      const run = get(parts[1]);
      const action = parts[2];
      if (!action) return json(run.row);
      if (action === "events") {
        const after = Number(url.searchParams.get("after") ?? 0);
        return json(run.events.filter((e) => e.seq > after));
      }
      if (action === "approval") {
        decide(run, Boolean((body as { approved: boolean }).approved));
        return json({ status: "running" });
      }
      if (action === "cancel") {
        clearTimeout(run.timer);
        finish(run, "cancelled", "Stopped by user");
        return json({ status: "cancelling" });
      }
      if (action === "undo") {
        if (!run.row.undoable) throw Error("This task has no changes to undo");
        const files = (run.row.changes ?? []).map((c) => c.path);
        Object.assign(run.row, { undone: true, undoable: false });
        push(run, "undo", { files });
        applied = false;
        return json({ status: "undone", files });
      }
      if (action === "forget") {
        if (["running", "waiting_approval"].includes(run.row.status))
          throw Error("Stop the task before deleting it");
        runs.delete(run.row.id);
        return json({ status: "deleted" });
      }
    }
    throw Error("Settings are fixed in the demo.");
  }

  return { request, demo: true };
}
