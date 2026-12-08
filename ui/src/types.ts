// Shared API types. These mirror the payloads emitted by src/codi/service.py and agent.py.

export type Provider = "ollama" | "openai" | "gemini";
export type Context = {
  provider: Provider;
  model: string;
  workspace: string;
  host_project?: string | null;
};
export type Config = Context & {
  api_version: number;
  edition: string;
  base_url: string | null;
  ollama_base_url: string;
  has_api_key: Record<"gemini" | "openai", boolean>;
  models: Record<Provider, string>;
  recent_workspaces: string[];
  locked: boolean;
  desktop_available: boolean;
  notice: string;
};
export type Run = {
  id: string;
  prompt: string;
  status: string;
  result: string;
  error: string;
  created: number;
  context: Context;
  sensitive: boolean;
  active_seconds: number;
  changes?: { path: string; created: boolean }[];
  undoable?: boolean;
  undone?: boolean;
};
export type Action = {
  id: string;
  name: string;
  args: Record<string, unknown>;
  diff?: string;
  preview_error?: string;
  sensitive?: boolean;
  access?: { path: string; reason: string }[];
  privacy_notice?: string;
};
export type RunEvent = {
  seq: number;
  kind: string;
  payload: {
    provider?: string;
    model?: string;
    actions?: Action[];
    name?: string;
    content?: unknown;
    output?: string;
    error?: boolean;
    steps?: number;
    tokens?: number;
    args?: Record<string, unknown>;
    sensitive?: boolean;
    duration_ms?: number;
    usage?: {
      input_tokens?: number;
      output_tokens?: number;
      total_tokens?: number;
    };
    context?: {
      estimated_input_tokens?: number;
      context_trimmed?: boolean;
      estimate_scale?: number;
    };
    files?: string[];
  };
};
export type Api = <T>(path: string, body?: unknown) => Promise<T>;
export type Folder = {
  path: string;
  parent: string;
  folders: string[];
  truncated: boolean;
};
export const providers: Record<Provider, string> = {
  ollama: "Ollama",
  openai: "OpenAI",
  gemini: "Gemini",
};
export const folderName = (path: string) => path.split(/[\\/]/).filter(Boolean).pop() || path;

export const ACTIVE_STATUSES = ["running", "waiting_approval", "cancelling"];
