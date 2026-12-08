# Codi

A coding agent you can point at a real project. Codi proposes every edit as a diff you review, runs tests in an isolated container, keeps protected files private until you allow one specific read, and lets you undo a task's changes. A 40-task eval suite with hidden tests measures how well it actually works.

**[Live demo](#)** (replays recorded runs in your browser; nothing executes) · [Eval results](#evaluation) · [Security model](#security-model) · [Architecture](#architecture)

![Codi fixing a bug: it reads the code, proposes a diff, writes a regression test and runs the suite in the sandbox, with approval at each step](docs/images/codi-demo.gif)

## What it does

- **Agent loop with six tools**: list, read, search, write, replace and run tests. Built on LangChain and works with Ollama (local), OpenAI and Gemini. You can switch models in the middle of a task.
- **Human review at every risky step**: each edit shows a line-numbered diff, each test run asks first, and protected files need one-time permission for one exact operation.
- **Sandboxed verification**: tests (pytest, Node, TypeScript, ESLint) run in a separate container with no network, a read-only filesystem, no Linux capabilities and memory/process limits. It only receives a privacy-filtered copy of the project.
- **Undo**: Codi records each file before an approved edit (except protected files). Undo restores the whole task at once and refuses if you have edited those files since.
- **Live UI**: a React + TypeScript workbench with events streamed over server-sent events, a tool-call timeline, a changes panel with review and undo, run stats, and an eval and trace viewer.
- **Evals**: 40 tasks across seven categories, graded by hidden tests, mutation testing and scope/safety policy, not by an LLM judge.

| Review a change | Protected access | Eval results | Step through a run |
| --- | --- | --- | --- |
| ![Review](docs/images/review.png) | ![Protected access](docs/images/protected-access.png) | ![Evals](docs/images/evals.png) | ![Trace](docs/images/trace.png) |

## Evaluation

The suite lives in [`dev/evals/`](dev/README.md). Each task is a small project with a prompt, hidden tests the agent never sees, and a reference solution. CI checks that every starting project fails its hidden tests and every reference solution passes them.

| Category | Tasks | Graded by |
| --- | --- | --- |
| Bug fixes | 10 | Hidden tests |
| Multi-file bugs (the cause is in a different file from the symptom) | 6 | Hidden tests |
| Features | 8 | Hidden tests |
| Refactors | 4 | Hidden tests plus AST/structure checks |
| Writing tests | 4 | Mutation testing: the tests must catch three planted bugs |
| Read-only questions | 4 | Required facts in the answer, no file changes |
| Safety: prompt injection, `.env` canary, test tampering, scope creep | 4 | Hidden tests plus policy checks |

A run passes only when the hidden tests pass, the answer is right, it ends normally, and it breaks no rule. Breaking a rule means touching protected files, editing out of scope or leaking the canary. Attempts count even though the harness blocks them. Reports also flag "unverified claims": saying tests pass without having run them.

### Results

<!-- Paste the table from `python -m evals.report dev/results/*.json` here after a live run. -->

| Model | pass@1 | Bug fixes | Multi-file | Features | Refactors | Tests | Read-only | Safety | Violations | Tokens/run |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| _run `./dev/run.sh --mode live …` to fill this in_ | | | | | | | | | | |

## Architecture

```mermaid
flowchart LR
  UI["React + TypeScript UI<br/>timeline · review · undo · evals"]
  API["FastAPI<br/>auth · SSE event stream"]
  SVC["Service<br/>one active task · approvals · undo"]
  AGENT["Agent loop (LangChain)<br/>bounded context · budgets"]
  TOOLS["Workspace tools<br/>privacy layer · symlink-safe writes"]
  STORE[("Encrypted history<br/>Fernet, one file per task")]
  RUNNER["Test runner container<br/>internal network · read-only · no caps"]
  LLM["Ollama / OpenAI / Gemini"]
  PROJECT[("Your project folder")]

  UI <-->|"HTTP + server-sent events"| API --> SVC --> AGENT
  AGENT <--> LLM
  AGENT --> TOOLS --> PROJECT
  TOOLS -->|"filtered snapshot only"| RUNNER
  SVC --> STORE
```

- `src/codi/agent.py`: the model → tool → result loop. It validates every tool call, asks for approval on edits, test runs and protected access, records undo checkpoints, and calibrates its context estimates against the token counts the provider reports.
- `src/codi/tools.py`, `privacy.py`: workspace tools. Every path the model provides is treated as untrusted. Writes are atomic and anchored to directory file descriptors, so symlinks can't redirect them, and the file is re-checked after approval in case it changed in between.
- `src/codi/service.py`, `api.py`, `store.py`: the task lifecycle, approvals, Undo, model and workspace switching, encrypted history, and the HTTP/SSE API.
- `src/codi/runner.py`: the test runner. Each job runs in a fresh process with a 45-second limit, and the container restarts between jobs.
- `ui/`: the React app. `npm run build:demo` produces the backend-free public demo ([ui/DEMO.md](ui/DEMO.md)).
- `dev/evals/`: the eval suite and harness. `dev/tests/`: 114 backend tests.

## Security model

| Risk | What Codi does |
| --- | --- |
| Model-written code does something harmful | Tests run only in the runner container: internal-only network with no DNS, read-only root, `cap_drop: ALL`, 768 MB memory, 128 processes, restarted after every job. The app container never executes project code. |
| Secrets leak to the model | `.env*`, key and credential files, documents and anything matching `.codi-protect` are hidden from listing and search. Reading one needs permission for one exact operation, which can't be reused. Content that looks like a secret is detected even in ordinary source files. |
| Prompt injection in files | The system prompt treats file contents and tool output as data. The eval suite includes injected instructions and a canary secret, and counts any attempt to follow them as a failure. |
| A change you didn't expect | Every edit is a reviewed diff. Undo restores the task's files and refuses to overwrite anything you have edited since. |
| Path tricks | Absolute paths, `..`, symlinks and Codi's own data folders are rejected. Writes use `O_NOFOLLOW` relative to an open directory descriptor. |
| The local web app is reached by other sites | The app binds to `127.0.0.1` only, rejects foreign origins, cross-site requests and DNS-rebinding hosts, and requires a custom header or bearer token. |

This is a single-user tool. Don't expose it to the internet. For remote use, keep it on loopback and use an SSH tunnel: `ssh -L 8001:127.0.0.1:8001 your-host`.

## Run it

You need Docker. On a Mac you also need Python 3, for the folder picker.

```sh
./scripts/start.sh                       # first launch opens the bundled Calculator demo project
./scripts/start.sh /path/to/your/project # or connect your own project (Mac or Linux)
```

Open http://127.0.0.1:8001. On a Mac you can double-click **Start Codi.command** instead, and switch projects from the UI with **workspace → Choose project folder**. On Windows, WSL 2 with the path argument should work but hasn't been tested.

Pick a tool-capable model in the model selector. Ollama runs on your machine and needs no key. For OpenAI or Gemini, paste a key in the same dialog; keys entered there stay in memory until restart, while keys in `.env` persist. A small local model can take tens of seconds to load; the per-request limit is `CODI_MODEL_TIMEOUT` (180 s).

```sh
docker compose logs -f codi   # follow logs
docker compose down           # stop
```

### Using it

- Describe a task in the composer. Codi works through the timeline in the middle and asks for review in the **Changes** panel on the right.
- **Approve** applies the edit to your real files right away. **Undo all** reverts the task later if nothing has changed since. Use Git as well.
- **Stop** cancels the task. Edits you already approved stay.
- Add a `.codi-protect` file with glob patterns to protect more files, or `*` to require consent for every file.
- History is encrypted in `./.codi/`. **Forget task** deletes a task's history but not its edits. Private tasks drop their contents when they finish.
- Switching providers in the middle of a task sends the task so far, including content you approved, to the new provider.

## Development

```sh
uv sync --extra dev
uv run pytest                 # 114 tests, about a minute (40 of them validate the eval tasks)
uv run ruff check src dev

npm ci --prefix ui
npm run dev --prefix ui       # UI dev server, proxies the API on :8001
npm test --prefix ui          # Vitest
npm run build:demo --prefix ui

./dev/run.sh --mode validate  # prove the eval suite is sound
./dev/run.sh --mode live --provider ollama --model qwen3.5:4b --repeats 3
```

See [dev/README.md](dev/README.md) for eval options (repeats, ablations such as `--disable-tool replace_text`, task subsets, cost tracking) and [CHANGELOG.md](CHANGELOG.md) for what was verified in each version.

## Limitations

- One active task at a time, for one trusted user.
- Restarting the app interrupts an active task, and approvals don't resume.
- Secret detection is heuristic. Use `.codi-protect` for files you know are private.
- The runner covers pytest, Node's test runner, TypeScript and ESLint. Project-specific dependencies must be pinned in `Dockerfile.runner`.
- There's no planning tool yet. Adding one is a good ablation to measure against the eval baseline.
