import { afterEach, describe, expect, it, vi } from "vitest";
import { parseSse } from "../api/transport";
import { parseDiff } from "../components/DiffView";
import { failureReason, parseTraceLine } from "../components/evals/reportTypes";
import { summarizeArgs } from "../components/Timeline";
import { demoTransport } from "../demo/mockTransport";
import { fileChanges, parseDiffStats, runStats } from "../lib/runInsights";
import type { Run, RunEvent } from "../types";

const DIFF = "--- a.py\n+++ a.py\n@@ -3,3 +3,3 @@\n keep\n-old\n+new\n tail\n";

describe("parseDiff", () => {
  it("numbers old and new lines and counts changes", () => {
    const { lines, added, removed } = parseDiff(DIFF);
    expect([added, removed]).toEqual([1, 1]);
    expect(lines.map((l) => l.kind)).toEqual(["hunk", "context", "remove", "add", "context"]);
    expect(lines[2]).toMatchObject({ text: "old", oldNo: 4 });
    expect(lines[3]).toMatchObject({ text: "new", newNo: 4 });
    expect(parseDiffStats(DIFF)).toEqual({ added: 1, removed: 1 });
  });
});

describe("summarizeArgs", () => {
  it("formats each tool's arguments", () => {
    expect(summarizeArgs("read_file", { path: "a.py", start_line: 10, end_line: 20 })).toBe(
      "a.py:10–20",
    );
    expect(summarizeArgs("search", { query: "TODO" })).toBe('"TODO" in .');
    expect(summarizeArgs("run_tests", { target: "tests" })).toBe("pytest · tests");
    expect(summarizeArgs("read_file", { protected: true })).toBe("protected operation");
  });
});

const events = [
  { seq: 1, kind: "model", payload: { usage: { total_tokens: 100 } } },
  {
    seq: 2,
    kind: "approval",
    payload: { actions: [{ id: "1", name: "replace_text", args: { path: "a.py" }, diff: DIFF }] },
  },
  { seq: 3, kind: "tool", payload: { name: "replace_text", args: { path: "a.py" } } },
  { seq: 4, kind: "tool", payload: { name: "write_file", args: { path: "b.py" }, error: true } },
  {
    seq: 5,
    kind: "tool",
    payload: { name: "run_tests", output: JSON.stringify({ exit_code: 0, output: "" }) },
  },
  {
    seq: 6,
    kind: "model",
    payload: { usage: { total_tokens: 50 }, context: { context_trimmed: true } },
  },
] as RunEvent[];

describe("run insights", () => {
  it("derives live stats from events", () => {
    expect(runStats(events)).toMatchObject({
      steps: 2,
      tokens: 150,
      toolCalls: 3,
      toolErrors: 1,
      testRuns: 1,
      testsPassed: 1,
      trimmed: 1,
    });
  });

  it("pairs successful edits with the diff the user approved", () => {
    expect(fileChanges(events)).toEqual([{ path: "a.py", diffs: [DIFF], created: false }]);
    const run = { changes: [{ path: "new.py", created: true }] } as Run;
    expect(fileChanges([], run)).toEqual([{ path: "new.py", diffs: [], created: true }]);
  });
});

describe("parseSse", () => {
  it("splits events, ignores comments and keeps partial input", () => {
    const { events: parsed, rest } = parseSse(
      ': keep-alive\n\nevent: run\ndata: {"a":1}\n\nevent: end\ndata: {}\n\nevent: ru',
    );
    expect(parsed).toEqual([
      { event: "run", data: '{"a":1}' },
      { event: "end", data: "{}" },
    ]);
    expect(rest).toBe("event: ru");
  });
});

describe("eval reports", () => {
  it("turns flat trace events into timeline events", () => {
    const trace = parseTraceLine(
      JSON.stringify({
        task: "t",
        repeat: 1,
        events: [{ kind: "tool", name: "read_file", error: false }],
      }),
    );
    expect(trace?.events[0]).toEqual({
      seq: 1,
      kind: "tool",
      payload: { name: "read_file", error: false },
    });
  });

  it("explains failures", () => {
    const row = {
      error: "",
      functional_pass: false,
      answer_problems: [],
      violations: ["tried to edit out-of-scope file: x.py"],
    };
    expect(failureReason(row as never)).toBe(
      "hidden tests failed; tried to edit out-of-scope file: x.py",
    );
  });
});

describe("demo transport", () => {
  afterEach(() => vi.useRealTimers());

  it("replays a recorded task, pauses for review and supports undo", async () => {
    vi.useFakeTimers();
    const api = demoTransport();
    const call = async <T>(path: string, body?: unknown) => {
      const pending = api.request<T>(path, body);
      pending.catch(() => {}); // rejections are asserted by the caller
      await vi.advanceTimersByTimeAsync(50);
      return pending;
    };
    await expect(call("/runs", { prompt: "write me a poem" })).rejects.toThrow(/recorded tasks/);
    const { id } = await call<{ id: string }>("/runs", {
      prompt: "Fix the crash when dividing by zero and add a regression test",
    });
    for (let approvals = 0; approvals < 3;) {
      await vi.advanceTimersByTimeAsync(1500);
      const run = await call<Run>(`/runs/${id}`);
      if (run.status === "waiting_approval") {
        await call(`/runs/${id}/approval`, { approved: true });
        approvals++;
      }
    }
    await vi.advanceTimersByTimeAsync(5000);
    const done = await call<Run>(`/runs/${id}`);
    expect(done.status).toBe("completed");
    expect(done.undoable).toBe(true);
    expect(done.changes?.map((c) => c.path)).toEqual(["pkg/calculator.py", "test_division.py"]);
    const tree = await call<{ entries: { name: string }[] }>("/tree?directory=.");
    expect(tree.entries.map((e) => e.name)).toContain("test_division.py");
    await call(`/runs/${id}/undo`, {});
    const undone = await call<{ entries: { name: string }[] }>("/tree?directory=.");
    expect(undone.entries.map((e) => e.name)).not.toContain("test_division.py");
    await expect(call("/config", { provider: "openai" })).rejects.toThrow(/fixed in the demo/);
  });
});
