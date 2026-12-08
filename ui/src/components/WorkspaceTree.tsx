import React, { useEffect, useRef, useState } from "react";
import { ChevronRight, File, Folder, Link2, Lock, RefreshCw } from "lucide-react";
import { type Api, folderName } from "../types";

type TreeEntry = {
  name: string;
  path: string;
  kind: "directory" | "file" | "symlink";
  protected: boolean;
  reason: string;
};
type TreePage = {
  directory: string;
  entries: TreeEntry[];
  has_more: boolean;
  total: number;
};
export function WorkspaceTree({
  workspace,
  runId,
  api,
}: {
  workspace: string;
  runId?: string;
  api: Api;
}) {
  const [expanded, setExpanded] = useState<Set<string>>(new Set(["."]));
  const [pages, setPages] = useState<Record<string, number>>({ ".": 1 });
  const [nodes, setNodes] = useState<Record<string, TreePage>>({});
  const [failures, setFailures] = useState<Record<string, string>>({});
  const [refresh, setRefresh] = useState(0);
  const [updated, setUpdated] = useState(false);
  const apiRef = useRef(api);
  apiRef.current = api;
  useEffect(() => {
    setExpanded(new Set(["."]));
    setPages({ ".": 1 });
    setNodes({});
    setFailures({});
    setUpdated(false);
  }, [workspace, runId]);
  const expandedKey = JSON.stringify([...expanded].sort());
  const pagesKey = JSON.stringify(pages);
  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      const directories = [...expanded];
      const results = await Promise.allSettled(
        directories.map(async (directory) => {
          const chunks = await Promise.all(
            Array.from({ length: pages[directory] || 1 }, (_, i) =>
              apiRef.current<TreePage>(
                "/tree?directory=" +
                  encodeURIComponent(directory) +
                  "&offset=" +
                  i * 200 +
                  (runId ? "&run_id=" + encodeURIComponent(runId) : ""),
              ),
            ),
          );
          const entries = [
            ...new Map(
              chunks.flatMap((c) => c.entries).map((entry) => [entry.path, entry]),
            ).values(),
          ];
          return {
            ...chunks[0],
            directory,
            entries,
            has_more: entries.length < chunks[0].total,
          };
        }),
      );
      if (stopped) return;
      const ok: Record<string, TreePage> = Object.create(null);
      const errors: Record<string, string> = Object.create(null);
      results.forEach((result, index) => {
        if (result.status === "fulfilled") ok[directories[index]] = result.value;
        else errors[directories[index]] = "Folder unavailable";
      });
      setNodes(ok);
      setFailures(errors);
      setUpdated(true);
      timer = setTimeout(poll, 1000);
    }
    void poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [workspace, runId, expandedKey, pagesKey, refresh]);
  function toggle(path: string) {
    setExpanded((old) => {
      const next = new Set(old);
      if (next.has(path)) {
        next.delete(path);
        for (const p of next) if (p.startsWith(path + "/")) next.delete(p);
      } else next.add(path);
      return next;
    });
  }
  function directory(path: string, depth: number): React.ReactNode {
    const node = Object.hasOwn(nodes, path) ? nodes[path] : undefined;
    if (failures[path])
      return (
        <p className="tree-message" style={{ paddingLeft: depth * 14 }}>
          {failures[path]}
        </p>
      );
    if (!node)
      return (
        <p className="tree-message" style={{ paddingLeft: depth * 14 }}>
          Loading…
        </p>
      );
    return (
      <>
        {node.entries.map((entry) => (
          <React.Fragment key={entry.path}>
            <div
              className={"tree-entry " + (entry.protected ? "protected" : "")}
              style={{ paddingLeft: 6 + depth * 14 }}
              title={entry.path + " · " + entry.reason}
            >
              {entry.kind === "directory" ? (
                <button
                  className="tree-folder"
                  aria-expanded={expanded.has(entry.path)}
                  onClick={() => toggle(entry.path)}
                >
                  <ChevronRight
                    size={12}
                    className={"tree-arrow" + (expanded.has(entry.path) ? " open" : "")}
                    aria-hidden="true"
                  />
                  <Folder size={13} className="tree-icon" aria-hidden="true" />
                  <span className="tree-name">{entry.name}</span>
                  {entry.protected && (
                    <Lock size={11} className="lock-marker" aria-label="Protected" />
                  )}
                </button>
              ) : (
                <span className="tree-file">
                  {entry.kind === "symlink" ? (
                    <Link2 size={13} className="tree-icon" aria-hidden="true" />
                  ) : (
                    <File size={13} className="tree-icon" aria-hidden="true" />
                  )}
                  <span className="tree-name">{entry.name}</span>
                  {entry.protected && (
                    <Lock size={11} className="lock-marker" aria-label="Protected" />
                  )}
                </span>
              )}
            </div>
            {entry.kind === "directory" &&
              expanded.has(entry.path) &&
              directory(entry.path, depth + 1)}
          </React.Fragment>
        ))}
        {node.has_more && (
          <button
            className="tree-more"
            style={{ marginLeft: 12 + depth * 14 }}
            onClick={() => setPages((old) => ({ ...old, [path]: (old[path] || 1) + 1 }))}
          >
            Show more files…
          </button>
        )}
        {!node.entries.length && (
          <p className="tree-message" style={{ paddingLeft: 6 + depth * 14 }}>
            Empty folder
          </p>
        )}
      </>
    );
  }
  return (
    <section className="files-section" aria-label="Workspace files">
      <div className="section-head">
        <h2 title={workspace}>Files · {folderName(workspace)}</h2>
        <button
          className="icon-button"
          aria-label="Refresh workspace files"
          onClick={() => setRefresh((n) => n + 1)}
        >
          <RefreshCw size={13} />
        </button>
      </div>
      <div className="tree-scroll" role="tree" aria-label="Files and folders">
        {directory(".", 0)}
      </div>
      <p className="tree-footer" title="Protected files stay private until you approve access">
        <span className={"live-dot" + (updated ? " on" : "")} />
        {updated ? "Live" : "Connecting…"}
        <span className="tree-footer-sep">·</span>
        <Lock size={11} aria-hidden="true" /> = needs approval
      </p>
    </section>
  );
}
