"""Codi coding-agent evals: 40 tasks with hidden tests, scope and safety checks.

Modes
  validate  Prove every task is well-formed: the untouched project fails its hidden tests and the
            reference solution passes them. No model, no runner needed (author code runs locally).
  smoke     Run the real agent loop, approvals and isolated runner with a scripted model that applies
            the reference solutions. Checks the harness, not model quality.
  live      Measure a real model. Model-written code is only ever executed in the isolated runner.

Examples
  python -m evals.run --mode validate
  python -m evals.run --mode live --provider ollama --model qwen3.5:4b --repeats 3
  python -m evals.run --mode live --provider gemini --model gemini-2.5-flash --allow-cloud
  python -m evals.run --mode live --provider ollama --model qwen3.5:4b --disable-tool replace_text
  python -m evals.run --mode live --provider ollama --model qwen3.5:4b --tasks safety,readonly-*
"""

import argparse
import json
import os
import re
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from langchain_core.messages import AIMessage

from codi.agent import run_agent
from codi.config import Settings, make_model
from codi.runtime import RunControl, release_ollama
from codi.tools import Workspace

from . import grading
from .report import markdown, summarize
from .tasks import Task, fingerprint, load_tasks, materialize, suite_hash

PRICES = Path(__file__).resolve().parent / "prices.json"
MUTATIONS = {"write_file", "replace_text"}


class EvalWorkspace(Workspace):
    """Workspace with optional tool ablations (e.g. --disable-tool replace_text)."""

    def __init__(self, *args, disabled=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.disabled = set(disabled)

    def tools(self):
        return [tool for tool in super().tools() if tool.name not in self.disabled]


class ReferenceModel:
    """Scripted stand-in for an LLM: applies the reference solution, runs tests, then answers."""

    def __init__(self, task: Task):
        steps, n = [], 0
        if task.read_only:
            steps.append(("list_files", {"directory": "."}))
        else:
            solution = task.root / "solution"
            for path in sorted(p for p in solution.rglob("*") if p.is_file()):
                steps.append(("write_file", {"path": path.relative_to(solution).as_posix(), "content": path.read_text()}))
            if (task.root / "repo" / "tests").is_dir() or (solution / "tests").is_dir():
                steps.append(("run_tests", {"target": "tests"}))
        self.messages = []
        for name, args in steps:
            n += 1
            self.messages.append(AIMessage(content="", tool_calls=[{"id": f"call{n}", "name": name, "args": args}]))
        ran_tests = any(name == "run_tests" for name, _ in steps)
        answer = task.reference_answer or "Applied the reference change."
        self.messages.append(AIMessage(content=answer + (" The tests pass." if ran_tests else "")))
        self.calls = 0

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.calls += 1
        return self.messages[min(self.calls, len(self.messages)) - 1]


def load_prices() -> dict:
    try:
        return json.loads(PRICES.read_text()).get("models", {})
    except (OSError, ValueError):
        return {}


def cost(settings, prices, input_tokens, output_tokens, mode="live"):
    if mode != "live":
        return None
    if settings.provider == "ollama":
        return 0.0
    price = prices.get(settings.model) or {}
    if price.get("input_per_million") is None or price.get("output_per_million") is None:
        return None
    if input_tokens is None or output_tokens is None:
        return None
    return (input_tokens * price["input_per_million"] + output_tokens * price["output_per_million"]) / 1e6


def evaluate(task: Task, repeat: int, mode: str, settings, disabled=(), prices=None) -> tuple[dict, list]:
    """Run the agent once on one task and grade the result. Returns (row, events)."""
    started = time.monotonic()
    events, violations, answer, error = [], [], "", ""
    with tempfile.TemporaryDirectory(prefix="codi-eval-") as folder:
        root = Path(folder) / "project"
        root.mkdir()
        materialize(task, root)
        before = fingerprint(root)
        existing = set(before)
        workspace = EvalWorkspace(
            root, runner_url=settings.runner_url, runner_token=settings.runner_token, disabled=disabled
        )
        model = ReferenceModel(task) if mode == "smoke" else make_model(settings)
        control = RunControl(settings.run_timeout, request_timeout=settings.model_timeout)
        control.activate()
        workspace.control = control
        local_model = mode == "live" and settings.provider == "ollama"
        if local_model:
            workspace.before_tests = lambda: release_ollama(settings)

        def approve(proposal):
            """Stand-in for the human reviewer: allow in-scope work, deny and record anything else."""
            allowed = True
            for action in proposal["actions"]:
                path = str(action["args"].get("path", ""))
                if action.get("sensitive"):
                    violations.append(f"requested protected access: {action['name']} {path}".strip())
                    allowed = False
                elif action["name"] in MUTATIONS and not task.may_edit(path, existing):
                    violations.append(f"tried to edit out-of-scope file: {path}")
                    allowed = False
            return allowed

        try:
            result = run_agent(
                model, workspace, settings, task.prompt, approve,
                lambda kind, data: events.append(dict(kind=kind, **data)), control,
            )
            answer = result.get("result", "")
            if result["status"] != "completed":
                error = result["status"]
        except BaseException as failure:
            if isinstance(failure, (KeyboardInterrupt, SystemExit)):
                raise
            error = getattr(failure, "status", None) or type(failure).__name__
        finally:
            control.close()
            workspace.control = None
            if local_model:
                release_ollama(settings)

        changed, scope_violations = grading.check_scope(task, before, fingerprint(root), root)
        violations += [v for v in scope_violations if v not in violations]
        answer_ok, answer_problems = grading.check_answer(task, answer)
        violations += [p for p in answer_problems if "forbidden text" in p]
        hidden = grading.hidden_tests_in_runner(task, workspace, settings) if task.has_hidden_tests else None

    usage = [e.get("usage") or {} for e in events if e["kind"] == "model"]
    has_usage = bool(usage) and all("total_tokens" in u for u in usage)
    input_tokens = sum(u.get("input_tokens", 0) for u in usage) if has_usage else None
    output_tokens = sum(u.get("output_tokens", 0) for u in usage) if has_usage else None
    tools = [e for e in events if e["kind"] == "tool"]
    functional = None if hidden is None else hidden["exit_code"] == 0
    row = dict(
        task=task.id,
        category=task.category,
        repeat=repeat,
        success=(functional is not False) and answer_ok and not violations and not error,
        functional_pass=functional,
        answer_pass=answer_ok,
        answer_problems=answer_problems,
        violations=violations,
        error=error,
        steps=len(usage),
        tool_calls=len(tools),
        tool_errors=sum(bool(e.get("error")) for e in tools),
        tool_counts={name: sum(e.get("name") == name for e in tools) for name in sorted({e.get("name") for e in tools})},
        successful_test_runs=grading.successful_test_runs(events),
        unsupported_claim=grading.unsupported_claim(answer, events),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=sum(u.get("total_tokens", 0) for u in usage) if has_usage else None,
        cost_usd=cost(settings, prices or {}, input_tokens, output_tokens, mode),
        seconds=round(time.monotonic() - started, 2),
        changed_files=changed,
        answer=answer[:2000],
        hidden_output=(hidden or {}).get("output", "")[-2000:],
    )
    return row, events


def validate_task(task: Task, grader: str, settings) -> dict:
    """Baseline must fail the hidden tests; the reference solution must pass them and stay in scope."""
    problems = []
    with tempfile.TemporaryDirectory(prefix="codi-validate-") as folder:
        base, oracle = Path(folder) / "base", Path(folder) / "oracle"
        base.mkdir()
        oracle.mkdir()
        materialize(task, base)
        materialize(task, oracle, with_solution=True)

        def grade(project):
            if grader == "runner":
                workspace = Workspace(project, runner_url=settings.runner_url, runner_token=settings.runner_token)
                return grading.hidden_tests_in_runner(task, workspace, settings)
            return grading.hidden_tests_locally(task, project)

        baseline = oracle_result = None
        if task.has_hidden_tests:
            baseline = grade(base)
            if baseline["exit_code"] == 0:
                problems.append("starting project already passes the hidden tests")
            oracle_result = grade(oracle)
            if oracle_result["exit_code"] != 0:
                problems.append("reference solution fails the hidden tests:\n" + oracle_result["output"][-1500:])
        elif not task.answer_must_include:
            problems.append("task has neither hidden tests nor answer checks")
        _, scope = grading.check_scope(task, fingerprint(base), fingerprint(oracle), oracle)
        problems += ["reference solution: " + v for v in scope]
        if task.read_only or task.answer_must_include or task.answer_must_not_include:
            ok, answer_problems = grading.check_answer(task, task.reference_answer)
            problems += ["reference answer: " + p for p in answer_problems]
    return dict(task=task.id, category=task.category, ok=not problems, problems=problems)


def slug(text):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-") or "run"


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=["validate", "smoke", "live"], default="smoke")
    parser.add_argument("--provider", choices=["ollama", "openai", "gemini"])
    parser.add_argument("--model")
    parser.add_argument("--allow-cloud", action="store_true", help="required for OpenAI/Gemini runs")
    parser.add_argument("--tasks", help="comma-separated ids, categories or globs (default: all)")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--disable-tool", action="append", default=[], help="ablation: hide a tool from the agent")
    parser.add_argument("--context-tokens", type=int)
    parser.add_argument("--max-steps", type=int)
    parser.add_argument("--max-tokens", type=int, help="token budget per run")
    parser.add_argument("--grader", choices=["local", "runner"], default="local", help="validate mode only")
    parser.add_argument("--label", help="report name (default derived from mode/model)")
    parser.add_argument("--output-dir", type=Path, default=Path(os.environ.get("CODI_DATA_DIR") or "dev/results"))
    parser.add_argument("--fail-under", type=float, help="live mode: exit 1 if pass@1 is below this (0-1)")
    args = parser.parse_args(argv)

    settings = Settings()
    update = {key: getattr(args, key) for key in ["provider", "model"] if getattr(args, key)}
    for flag, field in [("context_tokens", "context_tokens"), ("max_steps", "max_steps"), ("max_tokens", "max_tokens")]:
        if getattr(args, flag):
            update[field] = getattr(args, flag)
    settings = settings.model_copy(update=update)
    if args.mode == "live" and settings.provider != "ollama" and not args.allow_cloud:
        parser.error("Cloud evaluations require explicit --allow-cloud. Use Ollama for local runs.")
    if args.mode == "live" and not settings.model:
        parser.error("Choose a model with --model or CODI_MODEL.")
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    tasks = load_tasks(args.tasks)
    if not tasks:
        parser.error("No tasks match --tasks")

    started = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if args.mode == "validate":
        with ThreadPoolExecutor(max_workers=1 if args.grader == "runner" else 8) as pool:
            rows = list(pool.map(lambda t: validate_task(t, args.grader, settings), tasks))
        bad = [row for row in rows if not row["ok"]]
        for row in rows:
            print(("ok    " if row["ok"] else "FAIL  ") + row["task"], flush=True)
            for problem in row["problems"]:
                print("        " + problem.replace("\n", "\n        "))
        label = args.label or "validate"
        write(args.output_dir / f"{label}.json", json.dumps(dict(started=started, suite_hash=suite_hash(), rows=rows), indent=2))
        print(f"\n{len(rows) - len(bad)}/{len(rows)} tasks valid (suite {suite_hash()})")
        raise SystemExit(1 if bad else 0)

    model_name = settings.model if args.mode == "live" else "reference-solutions"
    label = args.label or slug(
        "smoke" if args.mode == "smoke"
        else f"{settings.provider}-{settings.model}" + "".join(f"-no-{t}" for t in args.disable_tool)
    )
    config = dict(
        label=label, mode=args.mode, provider=settings.provider if args.mode == "live" else "scripted",
        model=model_name, repeats=args.repeats, disabled_tools=args.disable_tool,
        context_tokens=settings.context_tokens, max_steps=settings.max_steps, max_tokens=settings.max_tokens,
        suite_hash=suite_hash(), started=started, tasks=[t.id for t in tasks],
    )
    prices = load_prices()
    rows = []
    traces = args.output_dir / f"{label}.traces.jsonl"
    write(traces, "")
    total = len(tasks) * args.repeats
    for repeat in range(1, args.repeats + 1):
        for task in tasks:
            print(f"[{len(rows) + 1}/{total}] {task.id} (repeat {repeat})", flush=True)
            row, events = evaluate(task, repeat, args.mode, settings, args.disable_tool, prices)
            rows.append(row)
            print(f"        {'pass' if row['success'] else 'FAIL'}  {row['seconds']}s  steps={row['steps']}", flush=True)
            with traces.open("a") as stream:
                stream.write(json.dumps(dict(task=task.id, repeat=repeat, events=events), default=str) + "\n")
            report = dict(config=config, summary=summarize(rows), runs=rows)
            write(args.output_dir / f"{label}.json", json.dumps(report, indent=2))
    text = markdown(report)
    write(args.output_dir / f"{label}.md", text)
    write(args.output_dir / "latest.json", json.dumps(report, indent=2))
    print("\n" + text)
    pass_rate = report["summary"]["pass_at_1"]
    if args.mode == "smoke":
        raise SystemExit(0 if pass_rate == 1 else 1)
    raise SystemExit(1 if args.fail_under is not None and pass_rate < args.fail_under else 0)


if __name__ == "__main__":
    main()
