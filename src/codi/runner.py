"""Private, one-job-per-container test runner. No project mounts or model credentials."""

import base64
import json
import os
import secrets
import selectors
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path, PurePosixPath

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask

app = FastAPI(docs_url=None, redoc_url=None)
started = time.monotonic()
lock = threading.Lock()
job = None
cancelled = threading.Event()


def authorize(request):
    token = os.environ.get("CODI_RUNNER_TOKEN", "")
    if (
        not token
        or token == "GENERATE_RUNNER_TOKEN"
        or not secrets.compare_digest(request.headers.get("Authorization", ""), "Bearer " + token)
    ):
        raise HTTPException(401, "Invalid runner token")


@app.get("/health")
def health():
    if job is not None:
        raise HTTPException(503, "Runner is recycling")
    return {"status": "ok"}


@app.post("/cancel/{job_id}")
def cancel(job_id: str, request: Request):
    authorize(request)
    if job == job_id:
        cancelled.set()
    return {"status": "stopping"}


def recycle():
    # Allow Docker's restart monitoring to settle and discard every child process between jobs.
    time.sleep(max(0.1, 10 - (time.monotonic() - started)))
    os._exit(0)


def command(framework, target):
    if not isinstance(target, str) or not target or target.startswith("-"):
        raise ValueError("Invalid target")
    path = PurePosixPath(target)
    if path.is_absolute() or ".." in path.parts or "\\" in target:
        raise ValueError("Invalid target")
    target = "./" + str(path)
    commands = {
        "pytest": ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--", target],
        "node": ["node", "--test"] + ([] if target == "./." else [target]),
        "typescript": ["tsc", "--noEmit"]
        + (
            ["--project", "tsconfig.json" if target == "./." else target]
            if target == "./." or target.endswith(".json")
            else [target]
        ),
        "eslint": ["eslint", target],
    }
    if framework not in commands:
        raise ValueError("Choose pytest, node, typescript or eslint")
    return commands[framework]


def execute(payload):
    argv = command(payload["framework"], payload.get("target", "."))
    files = payload.get("files")
    if not isinstance(files, dict) or not files or len(files) > 10000:
        raise ValueError("Invalid file snapshot")
    with tempfile.TemporaryDirectory(prefix="job-") as directory:
        root = Path(directory)
        total = 0
        for name, encoded in files.items():
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or not path.parts or "\\" in name:
                raise ValueError("Invalid snapshot path")
            data = base64.b64decode(encoded, validate=True)
            total += len(data)
            if len(data) > 1000000 or total > 32000000:
                raise ValueError("Snapshot is too large")
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        proc = subprocess.Popen(
            argv,
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env={
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "HOME": "/tmp",
                "CI": "true",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                "PYTHONPATH": str(root),
            },
        )
        output = bytearray()
        count = 0
        code = None
        deadline = time.monotonic() + 45
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while True:
                    if cancelled.is_set():
                        code = 130
                        break
                    if time.monotonic() >= deadline:
                        code = 124
                        break
                    if not selector.select(0.1):
                        continue
                    chunk = os.read(proc.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    count += len(chunk)
                    output.extend(chunk[: max(0, 24000 - len(output))])
                    if count > 1000000:
                        code = 125
                        break
            if code is None:
                while proc.poll() is None:
                    if cancelled.is_set():
                        code = 130
                        break
                    if time.monotonic() >= deadline:
                        code = 124
                        break
                    time.sleep(0.05)
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            proc.stdout.close()
        text = output.decode(errors="replace")
        if code == 124:
            text += "\nTimed out"
        if code == 130:
            text += "\nCancelled"
        return dict(exit_code=proc.returncode if code is None else code, output=text, truncated=count > 24000)


@app.post("/run")
async def run(request: Request):
    global job
    authorize(request)
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > 45000000:
            raise HTTPException(413, "Snapshot too large")
    try:
        payload = json.loads(content)
        job_id = payload["job_id"]
        if not isinstance(job_id, str) or len(job_id) != 32 or not job_id.isalnum():
            raise ValueError("Invalid job ID")
    except (ValueError, KeyError, TypeError) as failure:
        raise HTTPException(422, "Invalid job request") from failure
    with lock:
        if job is not None:
            raise HTTPException(503, "Runner busy")
        job = job_id
        cancelled.clear()
    # Blocking execution runs in a worker so /cancel remains responsive.
    from starlette.concurrency import run_in_threadpool

    try:
        result = await run_in_threadpool(execute, payload)
    except Exception:
        result = dict(
            exit_code=1,
            output="Runner rejected the snapshot or could not start the selected command.",
            truncated=False,
        )
    return JSONResponse(result, background=BackgroundTask(recycle))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=9000, access_log=False)
