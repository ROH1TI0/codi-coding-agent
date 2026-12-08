import { ArrowUp, Square } from "lucide-react";
import { useRef } from "react";

type Props = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  running: boolean;
  disabled: boolean;
  busy: boolean;
  hint: string;
  placeholder: string;
};

/** Bottom composer. A prompt always starts a new task; while a task runs it offers Stop. */
export function Composer({
  value,
  onChange,
  onSubmit,
  onStop,
  running,
  disabled,
  busy,
  hint,
  placeholder,
}: Props) {
  const area = useRef<HTMLTextAreaElement>(null);
  return (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault();
        if (!disabled && value.trim()) onSubmit();
      }}
    >
      <label className="sr-only" htmlFor="prompt">
        New task
      </label>
      <textarea
        id="prompt"
        ref={area}
        rows={2}
        value={value}
        maxLength={16000}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
            e.preventDefault();
            e.currentTarget.form?.requestSubmit();
          }
        }}
      />
      <div className="composer-row">
        <span className="composer-hint">{hint}</span>
        {running ? (
          <button type="button" className="button secondary small" disabled={busy} onClick={onStop}>
            <Square size={11} aria-hidden="true" /> Stop
          </button>
        ) : (
          <button
            className="button primary icon-only"
            disabled={disabled || busy || !value.trim()}
            aria-label="Start task"
          >
            <ArrowUp size={16} />
          </button>
        )}
      </div>
    </form>
  );
}
