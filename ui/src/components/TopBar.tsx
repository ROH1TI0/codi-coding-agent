import { ChevronDown, FileDiff, FolderOpen, Menu, PlayCircle } from "lucide-react";
import { type Config, folderName, providers } from "../types";

type Props = {
  config: Config | null;
  workspace: string;
  working: boolean;
  demo: boolean;
  showChangesButton: boolean;
  pendingReview: boolean;
  onWorkspace: () => void;
  onModel: () => void;
  onMenu: () => void;
  onChanges: () => void;
};

export function TopBar(props: Props) {
  const { config, workspace, working, demo } = props;
  return (
    <header className="topbar">
      <button
        className="icon-button menu-button"
        aria-label="Open navigation"
        onClick={props.onMenu}
      >
        <Menu size={18} />
      </button>
      <button
        className="selector workspace-selector"
        disabled={working || demo}
        title={
          demo ? "Fixed in the demo" : working ? "Finish or stop the active task first" : workspace
        }
        onClick={props.onWorkspace}
      >
        <FolderOpen size={15} aria-hidden="true" />
        <span className="selector-label">{workspace ? folderName(workspace) : "Workspace"}</span>
        {!demo && <ChevronDown size={14} aria-hidden="true" />}
      </button>
      {demo && (
        <span
          className="demo-badge"
          title="This page replays recorded runs in your browser. Nothing is executed."
        >
          <PlayCircle size={13} aria-hidden="true" /> Demo · replaying recorded runs
        </span>
      )}
      <div className="topbar-right">
        <button
          className="selector model-selector"
          disabled={demo}
          title={demo ? "Fixed in the demo" : config?.model}
          onClick={props.onModel}
        >
          <span className="model-dot" aria-hidden="true" />
          <span>{config ? providers[config.provider] : "Model"}</span>
          <span className="model-name">{config?.model || "Choose model"}</span>
          {!demo && <ChevronDown size={14} aria-hidden="true" />}
        </button>
        {props.showChangesButton && (
          <button
            className={"icon-button changes-button" + (props.pendingReview ? " attention" : "")}
            aria-label={props.pendingReview ? "Open review (waiting)" : "Open changes"}
            onClick={props.onChanges}
          >
            <FileDiff size={17} />
          </button>
        )}
      </div>
    </header>
  );
}
