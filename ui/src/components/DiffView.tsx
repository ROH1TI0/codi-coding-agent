type DiffLine = {
  kind: "add" | "remove" | "context" | "hunk";
  text: string;
  oldNo?: number;
  newNo?: number;
};

/** Parse a unified diff (as produced by difflib.unified_diff) into numbered lines. */
export function parseDiff(diff: string): {
  lines: DiffLine[];
  added: number;
  removed: number;
} {
  const lines: DiffLine[] = [];
  let oldNo = 0;
  let newNo = 0;
  let added = 0;
  let removed = 0;
  for (const raw of diff.replace(/\n$/, "").split("\n")) {
    if (raw.startsWith("---") || raw.startsWith("+++")) continue;
    const hunk = raw.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)/);
    if (hunk) {
      oldNo = Number(hunk[1]);
      newNo = Number(hunk[2]);
      lines.push({ kind: "hunk", text: raw });
    } else if (raw.startsWith("+")) {
      lines.push({ kind: "add", text: raw.slice(1), newNo: newNo++ });
      added++;
    } else if (raw.startsWith("-")) {
      lines.push({ kind: "remove", text: raw.slice(1), oldNo: oldNo++ });
      removed++;
    } else {
      lines.push({
        kind: "context",
        text: raw.slice(1),
        oldNo: oldNo++,
        newNo: newNo++,
      });
    }
  }
  return { lines, added, removed };
}

export function DiffView({ path, diff }: { path: string; diff: string }) {
  const { lines, added, removed } = parseDiff(diff);
  const isNewFile = diff.includes("@@ -0,0 ");
  return (
    <div className="diff">
      <div className="diff-header">
        <span className="diff-path">{path}</span>
        {isNewFile && <span className="diff-badge">new file</span>}
        <span className="diff-stat">
          <span className="diff-plus">+{added}</span> <span className="diff-minus">−{removed}</span>
        </span>
      </div>
      <div className="diff-body" role="table" aria-label={`Changes to ${path}`}>
        {lines.map((line, n) =>
          line.kind === "hunk" ? (
            <div key={n} className="diff-line hunk" role="row">
              <span className="diff-no" />
              <span className="diff-no" />
              <span className="diff-text">{line.text}</span>
            </div>
          ) : (
            <div key={n} className={"diff-line " + line.kind} role="row">
              <span className="diff-no">{line.oldNo ?? ""}</span>
              <span className="diff-no">{line.newNo ?? ""}</span>
              <span className="diff-text">
                <span className="diff-sign" aria-hidden="true">
                  {line.kind === "add" ? "+" : line.kind === "remove" ? "−" : " "}
                </span>
                {line.text}
              </span>
            </div>
          ),
        )}
        {!lines.length && <p className="help">No textual changes.</p>}
      </div>
    </div>
  );
}
