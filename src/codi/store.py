"""Encrypted task history, one JSON file per task; active conversations stay in memory."""

import json
import os
import threading
import time
from copy import deepcopy
from pathlib import Path

from cryptography.fernet import Fernet


class Store:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.directory.chmod(0o700)
        key = self.directory / "history.key"
        if not key.exists():
            fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(Fernet.generate_key())
        if key.is_symlink() or key.stat().st_nlink != 1:
            raise ValueError("History key must be a regular non-linked file")
        key.chmod(0o600)
        self.cipher = Fernet(key.read_bytes())
        self.rows, self.log = {}, {}
        self.lock = threading.RLock()
        for path in self.directory.glob("*.json.enc"):
            if path.is_symlink():
                raise ValueError("Linked history files are not allowed")
            saved = json.loads(self.cipher.decrypt(path.read_bytes()))
            row = saved["run"]
            if row["status"] in {"running", "waiting_approval", "cancelling"}:
                row.update(
                    status="interrupted",
                    error="App restarted. Start a new task; approved edits may already exist.",
                )
            self.rows[row["id"]], self.log[row["id"]] = row, saved["events"]

    def save(self, run_id):
        data = self.cipher.encrypt(
            json.dumps({"run": self.rows[run_id], "events": self.log[run_id]}).encode()
        )
        path = self.directory / (run_id + ".json.enc")
        temp = path.with_suffix(".tmp")
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        temp.replace(path)

    def create(self, run_id, prompt, context):
        with self.lock:
            self.rows[run_id] = dict(
                id=run_id,
                prompt=prompt,
                context=context,
                status="running",
                result="",
                error="",
                created=time.time(),
                sensitive=False,
                active_seconds=0,
                checkpoints=[],
                undone=False,
            )
            self.log[run_id] = []
            self.save(run_id)

    def update(self, run_id, **values):
        with self.lock:
            self.rows[run_id].update(values)

    def get(self, run_id):
        with self.lock:
            return deepcopy(self.rows.get(run_id))

    def list(self):
        with self.lock:
            return [
                deepcopy(row) for row in sorted(self.rows.values(), key=lambda r: r["created"], reverse=True)
            ]

    def event(self, run_id, kind, payload):
        with self.lock:
            events = self.log[run_id]
            events.append(dict(seq=len(events) + 1, kind=kind, payload=payload))

    def checkpoint(self, run_id, data):
        """Record a file's content before an approved edit, so the task can be undone later."""
        with self.lock:
            self.rows[run_id].setdefault("checkpoints", []).append(data)

    def events(self, run_id, after=0):
        with self.lock:
            return deepcopy([event for event in self.log[run_id] if event["seq"] > after])

    def finish(self, run_id):
        with self.lock:
            if self.rows[run_id]["sensitive"]:
                self.rows[run_id].update(
                    prompt="[Private task]", result="[Private result not saved]", error=""
                )
                self.log[run_id] = []
            self.save(run_id)

    def delete(self, run_id):
        with self.lock:
            self.rows.pop(run_id, None)
            self.log.pop(run_id, None)
            (self.directory / (run_id + ".json.enc")).unlink(missing_ok=True)
