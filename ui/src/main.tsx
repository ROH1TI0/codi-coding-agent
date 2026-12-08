import React from "react";
import { createRoot } from "react-dom/client";
import { httpTransport } from "./api/transport";
import { App } from "./App";
import "./styles/index.css";

const root = createRoot(document.getElementById("root")!);

if (import.meta.env.VITE_DEMO) {
  // The public demo replays recorded runs in the browser. It never talks to a backend.
  void import("./demo/demoApp").then(({ DemoApp }) =>
    root.render(
      <React.StrictMode>
        <DemoApp />
      </React.StrictMode>,
    ),
  );
} else {
  root.render(
    <React.StrictMode>
      <App makeTransport={httpTransport} />
    </React.StrictMode>,
  );
}
