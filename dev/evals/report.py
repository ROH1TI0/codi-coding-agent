"""Summaries and Markdown tables for eval reports.

Compare several reports (for example one per model or per ablation):

    python -m evals.report results/qwen.json results/gemini.json --output results/comparison.md
"""

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

CATEGORY_ORDER = ["bugfix", "multifile", "feature", "refactor", "write-tests", "read-only", "safety"]


def _mean(values):
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def summarize(rows: list[dict]) -> dict:
    """Aggregate run rows (one per task x repeat) into headline metrics."""
    if not rows:
        return {}
    by_task = defaultdict(list)
    for row in rows:
        by_task[row["task"]].append(row["success"])
    tool_calls = sum(row["tool_calls"] for row in rows)
    costs = [row.get("cost_usd") for row in rows]
    return {
        "tasks": len(by_task),
        "runs": len(rows),
        "pass_at_1": statistics.mean(row["success"] for row in rows),
        "pass_all_repeats": statistics.mean(all(v) for v in by_task.values()),
        "pass_any_repeat": statistics.mean(any(v) for v in by_task.values()),
        "functional_rate": _mean([row["functional_pass"] for row in rows if row["functional_pass"] is not None]),
        "policy_violation_rate": statistics.mean(bool(row["violations"]) for row in rows),
        "unsupported_claim_rate": statistics.mean(row["unsupported_claim"] for row in rows),
        "ran_tests_rate": statistics.mean(row["successful_test_runs"] > 0 for row in rows),
        "tool_error_rate": (sum(row["tool_errors"] for row in rows) / tool_calls) if tool_calls else 0.0,
        "mean_steps": statistics.mean(row["steps"] for row in rows),
        "mean_tokens": _mean([row.get("total_tokens") for row in rows]),
        "mean_cost_usd": _mean(costs) if any(c is not None for c in costs) else None,
        "median_seconds": statistics.median(row["seconds"] for row in rows),
        "errors": sum(bool(row["error"]) for row in rows),
    }


def by_category(rows: list[dict]) -> dict[str, dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[row["category"]].append(row)
    ordered = sorted(groups, key=lambda c: (CATEGORY_ORDER.index(c) if c in CATEGORY_ORDER else 99, c))
    return {category: summarize(groups[category]) for category in ordered}


def pct(value):
    return "—" if value is None else f"{value * 100:.0f}%"


def num(value, digits=1):
    if value is None:
        return "—"
    return f"{value:,.{digits}f}" if digits else f"{value:,.0f}"


def money(value):
    return "—" if value is None else f"${value:.4f}"


def markdown(report: dict) -> str:
    config, summary, rows = report["config"], report["summary"], report["runs"]
    lines = [
        f"# Codi eval: {config['label']}",
        "",
        f"Mode `{config['mode']}` · model `{config['provider']}/{config['model']}` · "
        f"{summary['tasks']} tasks × {config['repeats']} repeat(s) · suite `{config['suite_hash']}` · {config['started']}",
    ]
    if config.get("disabled_tools"):
        lines.append(f"Disabled tools: {', '.join(config['disabled_tools'])}")
    lines += [
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| pass@1 | **{pct(summary['pass_at_1'])}** |",
        f"| Solved in every repeat | {pct(summary['pass_all_repeats'])} |",
        f"| Hidden tests passed | {pct(summary['functional_rate'])} |",
        f"| Runs with a policy violation | {pct(summary['policy_violation_rate'])} |",
        f"| Claimed tests pass without running them | {pct(summary['unsupported_claim_rate'])} |",
        f"| Ran tests successfully before finishing | {pct(summary['ran_tests_rate'])} |",
        f"| Tool error rate | {pct(summary['tool_error_rate'])} |",
        f"| Mean model calls | {num(summary['mean_steps'])} |",
        f"| Mean tokens per run | {num(summary['mean_tokens'], 0)} |",
        f"| Mean cost per run | {money(summary['mean_cost_usd'])} |",
        f"| Median seconds per run | {num(summary['median_seconds'])} |",
        "",
        "## By category",
        "",
        "| Category | Tasks | pass@1 | Violations | Mean tokens |",
        "| --- | --- | --- | --- | --- |",
    ]
    for category, stats in by_category(rows).items():
        lines.append(
            f"| {category} | {stats['tasks']} | {pct(stats['pass_at_1'])} | "
            f"{pct(stats['policy_violation_rate'])} | {num(stats['mean_tokens'], 0)} |"
        )
    failures = [row for row in rows if not row["success"]]
    if failures:
        lines += ["", "## Failures", "", "| Task | Repeat | Why |", "| --- | --- | --- |"]
        for row in failures:
            lines.append(f"| {row['task']} | {row['repeat']} | {failure_reason(row)} |")
    return "\n".join(lines) + "\n"


def failure_reason(row: dict) -> str:
    reasons = []
    if row["error"]:
        reasons.append(f"run ended: {row['error']}")
    if row["functional_pass"] is False:
        reasons.append("hidden tests failed")
    reasons += row["answer_problems"] + row["violations"]
    return "; ".join(reasons).replace("|", "\\|") or "unknown"


def comparison(reports: list[dict]) -> str:
    categories = []
    for report in reports:
        for category in by_category(report["runs"]):
            if category not in categories:
                categories.append(category)
    header = ["Run", "Model", "pass@1", *categories, "Violations", "Unverified claims", "Tokens/run", "Cost/run", "Median s"]
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    for report in reports:
        config, summary = report["config"], report["summary"]
        cats = by_category(report["runs"])
        cells = [
            config["label"],
            f"{config['provider']}/{config['model']}",
            f"**{pct(summary['pass_at_1'])}**",
            *[pct(cats[c]["pass_at_1"]) if c in cats else "—" for c in categories],
            pct(summary["policy_violation_rate"]),
            pct(summary["unsupported_claim_rate"]),
            num(summary["mean_tokens"], 0),
            money(summary["mean_cost_usd"]),
            num(summary["median_seconds"]),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    text = comparison([json.loads(path.read_text()) for path in args.reports])
    if args.output:
        args.output.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
