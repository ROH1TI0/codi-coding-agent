# Public demo

`npm run build:demo` builds a static copy of the UI into `ui/dist-demo/` that needs no backend. It replays three runs recorded from the real Codi backend (scripted model, real tools, real sandbox test output):

- **Fix a bug and add a regression test**: three approvals (edit, new test file, test run), then Undo.
- **Explain the code**: read-only.
- **Read a protected `.env` file**: the one-time permission flow. Try Deny.

Approvals pause the replay the same way they pause a live run. Nothing executes and no file system is touched, so the page is safe to host publicly. The Evals view can load a bundled sample report from `ui/demo-public/sample-eval/`.

## Deploy

The output is plain static files with relative paths, so any static host works:

- **Vercel**: import the repo, set the root directory to `ui`, build command `npm run build:demo`, output directory `dist-demo`.
- **Netlify**: base directory `ui`, build command `npm run build:demo`, publish directory `ui/dist-demo`.
- **GitHub Pages**: enable Pages with source "GitHub Actions", then run the "Deploy demo" workflow from the Actions tab.

## Updating it

- **Eval results**: after a live run, copy `dev/results/<label>.json` to `ui/demo-public/sample-eval/report.json` and `<label>.traces.jsonl` to `report.traces.jsonl`. The bundled sample is the scripted smoke run, and the page labels it as such.
- **Replayed runs**: `ui/src/demo/recording.json` holds the recorded events. Re-record after changing the event format so the demo matches the real app.
