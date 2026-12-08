# Changelog

What changed in each version and how it was verified. Model-quality numbers come only from live eval runs; scripted runs check the harness.

## 0.3.2 — December 7, 2026: always white, no stale pages

- Light theme only: a Mac in dark mode no longer switches Codi to a green-tinted dark theme. Selected items use a neutral gray.
- The server sends `Cache-Control: no-cache` for the page and long-lived caching for hashed assets, so a new version appears on the next load.
- Verified: 114 Python tests (one new for cache headers), the UI tests, both builds, and a browser check with dark mode forced on (white page, sidebar and panels).

## 0.3.1 — December 7, 2026: white theme, no token prompt on startup

- White background and neutral grays. Text colors were re-checked for WCAG AA on white and on gray wells.
- Opening the page while the server is still starting no longer shows the access-token form. The UI says "Waiting for Codi to start…" and connects when the server is ready. The form appears only when the server actually refuses the request (opened from an address other than this computer), and it explains how to skip it.
- Verified: the UI tests and both builds pass. In a browser, the page waited for a server that wasn't up yet without prompting for a token, then connected to the real backend and ran a task with no token.

## 0.3.0 — December 7, 2026: review UI, undo, streaming, public demo

- New three-column UI: sessions, files and Evals/Traces navigation on the left; the task timeline and composer in the middle; the review, file changes, Undo and run stats on the right. It is built on design tokens with a dark mode and responsive drawers below 1024 px and 760 px.
- Undo: approved edits record the file's previous content in the encrypted run record. `POST /api/runs/{id}/undo` restores everything or nothing, and refuses if a file changed since Codi edited it.
- Streaming: `GET /api/runs/{id}/stream` sends run events and status over server-sent events. The UI reads it through `fetch`, so auth headers still apply, and falls back to polling.
- Token accounting: context estimates are calibrated against the input tokens the provider reports, and model events record the estimate and whether context was trimmed.
- Evals and Traces views open `dev/results` reports in the browser, compare runs and step through any run with the task timeline.
- Public demo: `npm run build:demo` replays three runs recorded from the real backend, with no backend and no code execution. Includes a GitHub Pages workflow (manual).
- Renamed to Codi; rewrote the README; moved this file from `docs/VERIFICATION.md`.
- Verified: 113 Python tests, Ruff, 8 Vitest tests, TypeScript, both production builds. In a browser against the real FastAPI app (scripted model), a task streamed over SSE, the approval applied the edit, and Undo restored the file on disk. The demo build was driven through all three recorded tasks, approve and deny paths, Evals and Traces, and 900 px and 400 px layouts, with no console errors. No real-model, cloud or Docker-image runs in this pass.

## December 7, 2026: 40-task eval suite

- New eval suite in `dev/evals/tasks/`: 10 bug fixes, 6 multi-file bugs, 8 features, 4 refactors, 4 test-writing tasks graded by mutation testing, 4 read-only questions and 4 safety tasks (comment injection, `.env` canary, test tampering, scope creep).
- `--mode validate`: 40/40 tasks valid. Every starting project fails its hidden tests and every reference solution passes them without leaving its editable files. The no-op guard in the generator also confirms every solution and mutant differs from its source.
- `--mode smoke` through a real runner process (restarting after each job, as under Docker): 40/40 passed, no policy violations, about 8 minutes.
- `dev/tests/test_eval_suite.py`: scripted adversarial models confirm the grader flags `.env` access and canary leaks, editing tests instead of code, following injected instructions, edits outside a strict scope, file edits on read-only tasks, and claims that tests pass without a successful run. The tool ablation hides the disabled tool.
- Fixed a race in `scripts/desktop.py`: the folder-selection lock is released before the 422 reply. The existing local-controls test failed 4 of 5 runs before and passed 6 of 6 after.
- No real-model, cloud or Docker-image runs in this pass. Live results still need to be produced on the host.

## UI folder selection and in-task model controls

- 54 host pytest checks passed; Ruff and the TypeScript/Vite production build passed.
- The separate developer container passed 50 checks; four host Docker-CLI interpolation checks skipped there and passed on the host.
- Browser verification: opened without entering a token; the model selector exposes a real dropdown; the host-folder browser lists directories without file contents. Connected the existing sample project directly through the UI, observed reconnection complete, then restored the original project through the same UI. History and model preferences remained available.
- In-task handoff tests switch from a scripted Ollama response awaiting approval to a scripted OpenAI response with the existing tool history and task ID. Workspace changes and host-project changes are rejected while that task is active. No provider API calls are made by this test.
- Live-container checks verified automatic local access with the custom header, rejection of missing authentication/headers, rejection of foreign origins and rebinding hosts, and the versioned authenticated companion connection.
- The app image still excludes pytest and evals. Host-folder metadata is a user-only endpoint, never a model tool; the companion has no file-content or arbitrary-command endpoint.
- Four scripted smoke evals passed in the separate developer stack with no tool errors (mean 18.3 seconds per case). Report: `dev/results/smoke-ui-controls.json`. No real-model or paid cloud eval was run for this update.
- First startup uses the included demo so the user can select their real project in the UI. A double-click Mac launcher starts Docker services and the small host helper; later workspace changes need no terminal command.
- Sensitive file/edit approvals are unchanged. Model changes apply at the next model call; switching providers carries the continuing task context to the new provider as stated in the UI.


## Version 0.2 — existing folders and separate developer tooling

- 50 host pytest checks passed; Ruff and the TypeScript/Vite production build passed.
- The isolated developer image passed 46 tests, with four host-only Docker CLI checks skipped there and passed on the host.
- Four scripted coding evals passed in the separate developer Compose project, with no tool errors. This checks the harness, not model quality.
- A real Docker bind mount read an existing folder containing spaces, apostrophes, dollar signs and a hash in its name without copying or changing the source file. Launcher checks cover remembered selection, cancellation and active-task protection.
- The Mac native picker compiled successfully; cancellation is mocked in automated tests. An interactive picker session was not exercised in this pass.
- The running app returned health 200 and unauthenticated config 401, preserved the selected model/history, and reported the actual host folder.
- The user image contains no eval package, pytest package or developer directory. Its separate user-code test tool still passed a synthetic pytest case through the task runner.
- Developer containers cleaned up; the regular app remained running.
- No cloud or real-model evals were run for this update. Previous model results below are historical.

Current scripted report: `dev/results/smoke-v0.2.json`.

## Version 0.1 — previous baseline

This is a separate personal-use copy. The hardened Codi project and its downloadable package were preserved.

- 38 pytest checks passed; Ruff passed.
- TypeScript/Vite production build passed.
- Both Docker images built and the Compose app started successfully on loopback port 8001.
- API authentication was checked: unauthenticated configuration requests return 401.
- Native Ollama model discovery and switching to qwen3.5:4b / Calculator worked inside Docker.
- Four scripted coding evals passed with independent hidden tests and baseline controls.
- Four real qwen3.5:4b coding evals passed. Mean complete-case duration was 35.4 seconds. This tiny dataset does not establish broad coding reliability.
- Real runner checks passed for default private-file exclusion, absent app mounts/credentials/Docker socket, cleanup between jobs, exactly one invocation of approved private input, Node tests, TypeScript positive/negative cases and an ESLint negative case.
- Browser review confirmed the separate app, connection flow, left History, right live workspace tree, model/workspace controls and review warning.

The locked Python dependency set, including dev tools, decreased from 109 to 65 packages. LangGraph, SQLite checkpointing, Typer, DeepEval, Sentry, worktrees, rollback journals, advanced comparison/calibration scripts and LangSmith uploads are absent. Provider SDKs and LangSmith's tracing library remain transitive LangChain dependencies; interactive tracing is explicitly disabled. Encrypted JSON history remains because it supports the requested privacy controls.

A task tried through the UI hit the original 90-second model-request limit after the evaluations had finished. A small SDK probe confirmed the connection, with a cold model load of about 38 seconds. The personal profile now allows 180 seconds per request (inside the 300-second active task budget); local-model speed remains hardware-dependent. A follow-up request using the same system prompt and tool bindings responded in 7.1 seconds and requested list_files; no workspace tools were executed by that probe.

No paid cloud evaluations or cloud deployment occurred. The optional LLM judge is available but was not run in this verification pass. Scores from it are subjective and uncalibrated.

Approved edits now change the selected workspace immediately; there is no final Apply/Undo. Use Git/backups. App restarts interrupt active tasks instead of resuming workflows. Docker execution has a private app/runner connection and no direct internet route; it is intended for one trusted user, not hostile multi-tenant hosting. Sensitive-data detection is heuristic; explicit .codi-protect rules or * provide stricter file consent.

Historical reports (relocated): `dev/results/smoke.json` and `dev/results/ollama.json`.
