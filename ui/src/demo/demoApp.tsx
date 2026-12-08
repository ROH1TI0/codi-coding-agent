import { App } from "../App";
import type { LoadedReport } from "../components/evals/reportTypes";
import { DEMO_PROMPTS, demoTransport } from "./mockTransport";

const transport = demoTransport();
const makeTransport = () => transport;

/** Bundled sample report (dev/results output copied into demo-public/). Replace with your live results. */
async function sampleReport(): Promise<LoadedReport[]> {
  const base = import.meta.env.BASE_URL + "sample-eval/";
  const [report, traces] = await Promise.all([
    fetch(base + "report.json").then((r) => r.json()),
    fetch(base + "report.traces.jsonl").then((r) => (r.ok ? r.text() : "")),
  ]);
  const { loadFiles } = await import("../components/evals/reportTypes");
  return loadFiles([
    new File([JSON.stringify(report)], "report.json"),
    new File([traces], "report.traces.jsonl"),
  ]);
}

export function DemoApp() {
  return (
    <App
      makeTransport={makeTransport}
      demo
      suggestions={DEMO_PROMPTS}
      sampleReport={sampleReport}
    />
  );
}
