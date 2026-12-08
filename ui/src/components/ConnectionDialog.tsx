import React, { useEffect, useRef, useState } from "react";
import { type Api, type Config, type Folder, type Provider, folderName, providers } from "../types";

export function ConnectionDialog({
  mode,
  config,
  api,
  onClose,
  onSaved,
}: {
  mode: "model" | "workspace";
  config: Config;
  api: Api;
  onClose: () => void;
  onSaved: (config: Config) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [provider, setProvider] = useState(config.provider);
  const [model, setModel] = useState(config.model);
  const [models, setModels] = useState(config.models);
  const [workspace, setWorkspace] = useState(config.workspace);
  const [ollamaUrl, setOllamaUrl] = useState(config.ollama_base_url);
  const [baseUrl, setBaseUrl] = useState(config.base_url || "");
  const [key, setKey] = useState("");
  const [installed, setInstalled] = useState<string[]>([]);
  const [localMessage, setLocalMessage] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [loadingModels, setLoadingModels] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [folder, setFolder] = useState<Folder | null>(null);
  const [browsing, setBrowsing] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  const [projectMessage, setProjectMessage] = useState("");
  const [hostFolder, setHostFolder] = useState<Folder | null>(null);
  const [hostPath, setHostPath] = useState(config.host_project || "");
  const [manualModel, setManualModel] = useState(false);
  const keyReady = provider === "ollama" || config.has_api_key[provider];

  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  useEffect(() => {
    if (mode !== "model") return;
    setInstalled([]);
    setLocalMessage("");
    if (provider !== "ollama" && !config.has_api_key[provider] && !key.trim()) {
      setLoadingModels(false);
      setInstalled([]);
      setLocalMessage("Enter your API key, then refresh to load available models.");
      return;
    }
    let stale = false;
    setLoadingModels(true);
    const timer = setTimeout(() => {
      api<{ models: string[]; reachable: boolean; error: string }>("/models", {
        provider,
        ollama_base_url: ollamaUrl,
        base_url: baseUrl || null,
        ...(key.trim() && provider !== "ollama" ? { api_key: key.trim() } : {}),
      })
        .then((result) => {
          if (stale) return;
          setInstalled(result.models);
          setLocalMessage(
            result.error ||
              (result.models.length
                ? provider === "ollama"
                  ? "Installed models. Choose one that supports tools."
                  : "Available models. Choose a model that supports tool calling."
                : provider === "ollama"
                  ? "No models installed yet. Pull a tool-capable model in Ollama, then refresh."
                  : "No models returned. You can enter a model ID manually."),
          );
          if (provider === "ollama" && result.models.length)
            setModel((current) => current || result.models[0]);
        })
        .catch((e) => {
          if (!stale) setLocalMessage(String(e.message || e));
        })
        .finally(() => {
          if (!stale) setLoadingModels(false);
        });
    }, 250);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [mode, provider, ollamaUrl, baseUrl, refresh]);

  function changeProvider(next: Provider) {
    const choices = { ...models, [provider]: model };
    setModels(choices);
    setProvider(next);
    setModel(choices[next] || "");
    setKey("");
    setError("");
    setInstalled([]);
    setLocalMessage("");
    setLoadingModels(next === "ollama" || config.has_api_key[next]);
  }
  async function browse(path: string) {
    setBrowsing(true);
    setError("");
    try {
      setFolder(await api<Folder>("/workspaces?path=" + encodeURIComponent(path)));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBrowsing(false);
    }
  }
  async function browseHost(path?: string) {
    setBrowsing(true);
    setError("");
    try {
      const next = await api<Folder>(
        "/desktop/folders" + (path ? "?path=" + encodeURIComponent(path) : ""),
      );
      setHostFolder(next);
      setHostPath(next.path);
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBrowsing(false);
    }
  }
  async function chooseProject(path: string) {
    setReconnecting(true);
    setError("");
    setProjectMessage("Connecting your project…");
    try {
      const result = await api<{ status: string; project?: string }>("/desktop/project", { path });
      setProjectMessage("Connecting your project…");
      for (let attempt = 0; attempt < 150; attempt++) {
        await new Promise((resolve) => setTimeout(resolve, 1000));
        try {
          const state = await api<{ status: string }>("/desktop/status");
          if (state.status === "failed") throw Error("restart-failed");
          const next = await api<Config>("/config");
          if (next.host_project === result.project && !next.locked) {
            onSaved(next);
            return;
          }
        } catch (error) {
          if ((error as Error).message === "restart-failed")
            throw Error("Could not reconnect the folder. See .codi/desktop-switch.log.");
          // The container is temporarily unavailable while its folder mount changes.
        }
      }
      throw Error("Reconnection is taking longer than expected. Refresh the page shortly.");
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setReconnecting(false);
    }
  }
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const next = await api<Config>("/config", {
        provider,
        model: model.trim(),
        workspace: workspace.trim(),
        base_url: baseUrl.trim() || null,
        ollama_base_url: ollamaUrl.trim(),
        ...(key.trim() && provider !== "ollama" ? { api_key: key.trim() } : {}),
      });
      setKey("");
      onSaved(next);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }
  return (
    <dialog
      ref={dialog}
      onCancel={onClose}
      aria-labelledby="connection-title"
      className="settings-dialog"
    >
      <form onSubmit={(e) => void save(e)}>
        <div className="dialog-heading">
          <h2 id="connection-title">
            {mode === "model" ? "Choose a model" : "Choose a workspace"}
          </h2>
          <button type="button" className="icon" onClick={onClose} aria-label="Close selection">
            ×
          </button>
        </div>
        {config.locked && (
          <p className="note">
            {mode === "workspace"
              ? "Finish or stop the active task before changing workspace."
              : "Your choice applies to the next model call. The current response finishes first. Switching providers sends the continuing task context to the new provider."}
          </p>
        )}
        {mode === "model" && (
          <>
            <label htmlFor="provider">Provider</label>
            <select
              id="provider"
              value={provider}
              onChange={(e) => changeProvider(e.target.value as Provider)}
            >
              <option value="ollama">Ollama · local</option>
              <option value="openai">OpenAI</option>
              <option value="gemini">Gemini</option>
            </select>
            <div className="field-heading">
              <label htmlFor="model">Model</label>
              {
                <button
                  className="text-button"
                  type="button"
                  disabled={loadingModels}
                  onClick={() => setRefresh((n) => n + 1)}
                >
                  {loadingModels ? "Checking…" : "Refresh models"}
                </button>
              }
            </div>
            <select id="model" value={model} onChange={(e) => setModel(e.target.value)} required>
              <option value="" disabled>
                {loadingModels ? "Loading models…" : "Choose a model"}
              </option>
              {model && !installed.includes(model) && <option value={model}>{model}</option>}
              {installed.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
            <button
              className="text-button"
              type="button"
              onClick={() => setManualModel((value) => !value)}
            >
              {manualModel ? "Hide custom model" : "Enter a custom model ID"}
            </button>
            {manualModel && (
              <input
                aria-label="Custom model ID"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                maxLength={200}
                placeholder="Model ID"
              />
            )}
            {provider === "ollama" ? (
              <>
                <p className="help">Runs through your Ollama server. No model API key required.</p>
                {localMessage && (
                  <p className="help" role="status">
                    {localMessage}
                  </p>
                )}
              </>
            ) : (
              <>
                <label htmlFor="provider-key">
                  {providers[provider]} API key{" "}
                  {keyReady && <span className="configured">configured</span>}
                </label>
                <input
                  id="provider-key"
                  type="password"
                  autoComplete="new-password"
                  value={key}
                  onChange={(e) => setKey(e.target.value)}
                  placeholder={
                    keyReady ? "Leave blank to keep the current key" : "Enter your API key"
                  }
                  required={!keyReady}
                />
                <p className="help">
                  New keys stay in the server’s memory until it restarts. Existing .env keys remain
                  available.
                </p>
                {localMessage && (
                  <p className="help" role="status">
                    {localMessage}
                  </p>
                )}
              </>
            )}
            <details className="advanced">
              <summary>Connection address</summary>
              {provider === "ollama" ? (
                <>
                  <label htmlFor="ollama-url">Ollama server</label>
                  <input
                    id="ollama-url"
                    type="url"
                    value={ollamaUrl}
                    onChange={(e) => setOllamaUrl(e.target.value)}
                    required
                  />
                </>
              ) : provider === "openai" ? (
                <>
                  <label htmlFor="base-url">OpenAI-compatible base URL (optional)</label>
                  <input
                    id="base-url"
                    type="url"
                    value={baseUrl}
                    onChange={(e) => setBaseUrl(e.target.value)}
                    placeholder="https://api.openai.com/v1"
                  />
                </>
              ) : (
                <p className="help">Uses the Google Gemini API.</p>
              )}
            </details>
          </>
        )}
        {mode === "workspace" && (
          <>
            {config.host_project && (
              <p className="help">
                Connected folder: <strong>{config.host_project}</strong>
              </p>
            )}
            <button
              type="button"
              className="secondary"
              disabled={config.locked || reconnecting || !config.desktop_available}
              onClick={() => void browseHost(config.host_project || undefined)}
            >
              {reconnecting ? "Connecting…" : "Choose project folder…"}
            </button>
            <p className="help" role="status">
              {projectMessage ||
                (config.desktop_available
                  ? "Choose an existing project on your Mac. No copying is needed."
                  : "Start Codi with scripts/start.sh once to enable folder selection.")}
            </p>
            {hostFolder && (
              <section className="folder-browser" aria-label="Project folders on your Mac">
                <label htmlFor="host-folder">Project folder on your Mac</label>
                <div className="folder-input">
                  <input
                    id="host-folder"
                    value={hostPath}
                    onChange={(e) => setHostPath(e.target.value)}
                    disabled={reconnecting}
                    spellCheck={false}
                  />
                  <button
                    type="button"
                    className="secondary"
                    disabled={browsing || reconnecting}
                    onClick={() => void browseHost(hostPath)}
                  >
                    Open
                  </button>
                </div>
                <div className="folder-toolbar">
                  <button
                    type="button"
                    className="text-button"
                    disabled={browsing || reconnecting || hostFolder.parent === hostFolder.path}
                    onClick={() => void browseHost(hostFolder.parent)}
                  >
                    ↑ Parent
                  </button>
                  <button
                    type="button"
                    className="text-button"
                    disabled={reconnecting}
                    onClick={() => setHostFolder(null)}
                  >
                    Close browser
                  </button>
                </div>
                <p className="folder-path">{hostFolder.path}</p>
                <div className="folder-list">
                  {hostFolder.folders.map((name) => (
                    <button
                      type="button"
                      key={name}
                      disabled={browsing || reconnecting}
                      onClick={() =>
                        void browseHost(hostFolder.path.replace(/\/$/, "") + "/" + name)
                      }
                    >
                      {name}
                      <span>›</span>
                    </button>
                  ))}
                  {!hostFolder.folders.length && <p className="help">No subfolders</p>}
                </div>
                {hostFolder.truncated && (
                  <p className="help">
                    First 200 folders shown. Enter a full path above for another folder.
                  </p>
                )}
                <button
                  type="button"
                  className="secondary use-folder"
                  disabled={config.locked || reconnecting || hostFolder.path === "/"}
                  onClick={() => void chooseProject(hostFolder.path)}
                >
                  Connect this project
                </button>
                <p className="help">
                  Approved edits change the original files. Only the connected project is mounted in
                  Codi.
                </p>
              </section>
            )}
            <label htmlFor="workspace">Folder within this project</label>
            <div className="folder-input">
              <input
                id="workspace"
                value={workspace}
                onChange={(e) => setWorkspace(e.target.value)}
                required
                disabled={config.locked || reconnecting}
                spellCheck={false}
              />
              <button
                type="button"
                className="secondary"
                onClick={() => void browse(workspace)}
                disabled={config.locked || browsing}
              >
                {browsing ? "Opening…" : "Browse"}
              </button>
            </div>
            <p className="help">
              Browse a subfolder below, or choose another project above. Connecting a different
              project restarts Codi.
            </p>
            {!folder && config.recent_workspaces.filter((p) => p !== workspace).length > 0 && (
              <div className="recents">
                {config.recent_workspaces
                  .filter((p) => p !== workspace)
                  .map((p) => (
                    <button type="button" title={p} key={p} onClick={() => setWorkspace(p)}>
                      {folderName(p)}
                    </button>
                  ))}
              </div>
            )}
            {folder && (
              <section className="folder-browser" aria-label="Folder browser">
                <div className="folder-toolbar">
                  <button
                    type="button"
                    className="text-button"
                    disabled={browsing || folder.parent === folder.path}
                    onClick={() => void browse(folder.parent)}
                  >
                    ↑ Parent
                  </button>
                  <button type="button" className="text-button" onClick={() => setFolder(null)}>
                    Close browser
                  </button>
                </div>
                <p className="folder-path">{folder.path}</p>
                <div className="folder-list">
                  {folder.folders.map((name) => (
                    <button
                      type="button"
                      key={name}
                      disabled={browsing}
                      onClick={() => void browse(folder.path.replace(/\/$/, "") + "/" + name)}
                    >
                      {name}
                      <span>›</span>
                    </button>
                  ))}
                  {!folder.folders.length && <p className="help">No subfolders</p>}
                </div>
                {folder.truncated && (
                  <p className="help">
                    First 200 folders shown. Enter a full path to open another.
                  </p>
                )}
                <button
                  type="button"
                  className="secondary use-folder"
                  onClick={() => {
                    setWorkspace(folder.path);
                    setFolder(null);
                  }}
                >
                  Use this folder
                </button>
              </section>
            )}
          </>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div className="dialog-actions">
          <button type="button" className="text-button" onClick={onClose}>
            Cancel
          </button>
          <button
            className="primary"
            disabled={
              saving ||
              reconnecting ||
              (mode === "workspace" && config.locked) ||
              (mode === "model" && !model.trim()) ||
              !workspace.trim()
            }
          >
            {saving ? "Applying…" : mode === "model" ? "Use model" : "Use workspace"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
