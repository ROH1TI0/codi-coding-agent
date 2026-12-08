#!/usr/bin/env python3
"""Small Mac companion: folder-name browser and fixed Codi restart command.

No file-content endpoint, arbitrary command endpoint, recursive scan or Docker socket proxy.
"""

import argparse
import hashlib
import json
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / ".codi"
PORT = 8765
VERSION = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
GUARD = threading.Lock()


def read_token():
    return (DATA / "desktop-token").read_text().strip()


def health(token):
    request = Request(f"http://127.0.0.1:{PORT}/health", headers={"Authorization": "Bearer " + token})
    try:
        with urlopen(request, timeout=2) as response:
            return json.load(response)
    except Exception:
        return {}


def ensure():
    DATA.mkdir(mode=0o700, exist_ok=True)
    token_path = DATA / "desktop-token"
    if not token_path.exists():
        fd = os.open(token_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(secrets.token_hex(32))
    token = read_token()
    current = health(token)
    if current.get("root") == str(ROOT) and current.get("version") == VERSION:
        return
    if current.get("root") == str(ROOT) and isinstance(current.get("pid"), int):
        os.kill(current["pid"], signal.SIGTERM)
        for _ in range(30):
            if not health(token):
                break
            time.sleep(0.1)
    with open(DATA / "desktop.log", "ab") as log:
        subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--serve"],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    for _ in range(30):
        current = health(token)
        if current.get("root") == str(ROOT) and current.get("version") == VERSION:
            return
        time.sleep(0.1)
    raise SystemExit("Could not start the Codi folder picker helper (port 8765). See .codi/desktop.log.")


def project_path(value, allow_root=False):
    if not isinstance(value, str) or not Path(value).is_absolute() or "\n" in value or "\r" in value:
        raise ValueError("Choose an absolute folder path")
    path = Path(value).resolve(strict=True)
    if not path.is_dir() or (path == Path("/") and not allow_root):
        raise ValueError("Choose a project folder")
    if any(part.startswith(".") for part in path.parts):
        raise ValueError("Private folders are not available in the project browser")
    return path


def restart(project):
    time.sleep(2)  # Let the app return its reconnect response before recreating it.
    status = "failed"
    try:
        with open(DATA / "desktop-switch.log", "wb") as log:
            result = subprocess.run(
                ["bash", str(ROOT / "scripts/start.sh"), "--project", str(project)],
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
            )
        if result.returncode == 0:
            status = "ready"
    finally:
        (DATA / "desktop-status.json").write_text(json.dumps({"status": status, "project": str(project)}))
        GUARD.release()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # Never log tokens or selected paths.

    def reply(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def authorized(self):
        # Browsers cannot access this companion: only the authenticated app can.
        value = self.headers.get("Authorization", "")
        return not self.headers.get("Origin") and secrets.compare_digest(value, "Bearer " + read_token())

    def do_GET(self):
        if not self.authorized():
            self.reply(401, {"error": "Unauthorized"})
        elif self.path == "/health":
            self.reply(200, {"root": str(ROOT), "version": VERSION, "pid": os.getpid()})
        elif urlsplit(self.path).path == "/folders":
            try:
                values = parse_qs(urlsplit(self.path).query)
                root = project_path(values.get("path", [str(Path.home())])[0], allow_root=True)
                names = []
                with os.scandir(root) as entries:
                    for entry in entries:
                        if (
                            not entry.name.startswith(".")
                            and not entry.is_symlink()
                            and entry.is_dir(follow_symlinks=False)
                        ):
                            names.append(entry.name)
                names.sort(key=str.casefold)
                self.reply(
                    200,
                    {
                        "path": str(root),
                        "parent": str(root.parent),
                        "folders": names[:200],
                        "truncated": len(names) > 200,
                    },
                )
            except (OSError, ValueError):
                self.reply(422, {"error": "Choose an accessible project folder"})
        elif self.path == "/status":
            status = DATA / "desktop-status.json"
            self.reply(200, json.loads(status.read_text()) if status.exists() else {"status": "ready"})
        else:
            self.reply(404, {})

    def do_POST(self):
        if not self.authorized():
            self.reply(401, {"error": "Unauthorized"})
            return
        if self.path != "/connect":
            self.reply(404, {})
            return
        if not GUARD.acquire(blocking=False):
            self.reply(409, {"error": "Folder selection already in progress"})
            return
        handed_off = False
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                raise ValueError("Invalid request")
            body = json.loads(self.rfile.read(length))
            project = project_path(body["path"])
            (DATA / "desktop-status.json").write_text(
                json.dumps({"status": "restarting", "project": str(project)})
            )
            threading.Thread(target=restart, args=(project,), daemon=True).start()
            handed_off = True
            self.reply(200, {"status": "restarting", "project": str(project)})
        except (OSError, ValueError, KeyError, TypeError):
            # Release before replying, so a client that retries right away is not told "in progress".
            GUARD.release()
            self.reply(422, {"error": "Choose an existing project folder"})
            return
        except BaseException:
            if not handed_off:
                GUARD.release()
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ensure", action="store_true")
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args()
    if args.ensure:
        ensure()
    elif args.serve:
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
