"""One background task with in-memory approvals and a small encrypted history store."""

import json
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from .agent import run_agent
from .config import Configuration, make_model
from .runtime import RunControl, RunStopped, release_ollama
from .store import Store
from .tools import Workspace

CHOICES = ("provider", "model", "workspace", "base_url", "ollama_base_url")
DEFAULT_MODELS = {"ollama": "", "openai": "", "gemini": ""}


class ConfigurationError(ValueError):
    pass


class Service:
    def __init__(self, settings, model=None):
        self.settings = settings.model_copy(update={"data_dir": settings.data_dir.resolve()})
        self.store = Store(self.settings.data_dir)
        self.preferences = self.settings.data_dir / "preferences.json"
        self.models = {**DEFAULT_MODELS, settings.provider: settings.model}
        self.recent_workspaces = []
        self.notice = ""
        if self.preferences.exists():
            saved = json.loads(self.preferences.read_text())
            choice = Configuration(**{key: saved[key] for key in CHOICES})
            root = Path(choice.workspace).expanduser().resolve()
            self.settings = self.settings.model_copy(
                update=choice.model_dump(exclude={"api_key", "workspace"})
            )
            if root.is_dir() and (
                settings.workspaces_root is None or root.is_relative_to(settings.workspaces_root.resolve())
            ):
                self.settings = self.settings.model_copy(update={"workspace": root})
            else:
                self.notice = "Connected to the selected project folder."
            self.models.update({k: v for k, v in saved.get("models", {}).items() if k in DEFAULT_MODELS})
            self.recent_workspaces = [
                path
                for path in saved.get("recent_workspaces", [])
                if isinstance(path, str)
                and (
                    settings.workspaces_root is None
                    or Path(path).is_relative_to(settings.workspaces_root.resolve())
                )
            ][:8]
        self.validate_root(self.settings.workspace)
        self.workspace = self.make_workspace(self.settings.workspace)
        self.model = model
        self.injected_model = model is not None
        self.lock = threading.RLock()
        self.condition = threading.Condition(self.lock)
        self.active = None
        self.switching_project = False
        self.control = None
        self.decision = None
        self.volatile = {}
        self.pool = ThreadPoolExecutor(max_workers=1)

    def validate_root(self, root):
        if self.settings.workspaces_root and not Path(root).resolve().is_relative_to(
            self.settings.workspaces_root.resolve()
        ):
            raise ConfigurationError("Choose a mounted folder under " + str(self.settings.workspaces_root))

    def make_workspace(self, root):
        return Workspace(
            Path(root),
            protected_roots=[self.settings.data_dir],
            runner_url=self.settings.runner_url,
            runner_token=self.settings.runner_token,
        )

    @staticmethod
    def context(settings):
        return {
            "provider": settings.provider,
            "model": settings.model,
            "workspace": str(settings.workspace.expanduser().resolve()),
            "host_project": settings.host_project,
            "base_url": settings.base_url,
            "ollama_base_url": settings.ollama_base_url,
        }

    def locked(self):
        return self.active is not None

    def configuration(self):
        with self.lock:
            return {
                **self.context(self.settings),
                "api_version": 1,
                "edition": "simple",
                "models": dict(self.models),
                "has_api_key": {
                    "gemini": bool(
                        self.settings.gemini_api_key and self.settings.gemini_api_key.get_secret_value()
                    ),
                    "openai": bool(
                        self.settings.openai_api_key and self.settings.openai_api_key.get_secret_value()
                    ),
                },
                "recent_workspaces": list(self.recent_workspaces),
                "locked": self.locked() or self.switching_project,
                "active_task": self.locked(),
                "desktop_available": bool(self.settings.desktop_token),
                "max_steps": self.settings.max_steps,
                "notice": self.notice,
            }

    def configure(self, choice):
        with self.lock:
            try:
                workspace = Workspace(
                    Path(choice.workspace).expanduser(),
                    runner_url=self.settings.runner_url,
                    runner_token=self.settings.runner_token,
                    protected_roots=[self.settings.data_dir],
                )
            except (OSError, ValueError) as e:
                raise ConfigurationError("Choose an existing, accessible folder") from e
            self.validate_root(workspace.root)
            values = {**choice.model_dump(exclude={"api_key"}), "workspace": workspace.root}
            candidate = self.settings.model_copy(update=values)
            if self.switching_project:
                raise ValueError("Wait for the project folder to reconnect")
            if self.locked() and workspace.root != self.workspace.root:
                raise ValueError("Finish or stop the active task before changing workspace")
            if choice.api_key and choice.api_key.get_secret_value().strip() and choice.provider != "ollama":
                candidate = candidate.model_copy(update={choice.provider + "_api_key": choice.api_key})
            key = getattr(candidate, choice.provider + "_api_key", None)
            connection_changed = any(
                getattr(candidate, key) != getattr(self.settings, key)
                for key in ["provider", "model", "base_url", "ollama_base_url"]
            )
            if (
                choice.provider != "ollama"
                and connection_changed
                and not (key and key.get_secret_value().strip())
            ):
                raise ConfigurationError(
                    f"Enter your {'Gemini' if choice.provider == 'gemini' else 'OpenAI'} API key"
                )
            models = {**self.models, choice.provider: choice.model}
            recent = list(dict.fromkeys([str(workspace.root), *self.recent_workspaces]))[:8]
            # Persist only nonsecret choices. Cloud keys entered in the UI stay in server memory.
            payload = {**self.context(candidate), "models": models, "recent_workspaces": recent}
            temporary = self.preferences.with_suffix(".tmp")
            with open(temporary, "w", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
                json.dump(payload, f, indent=2)
            temporary.replace(self.preferences)
            self.settings, self.workspace = candidate, workspace
            self.models, self.recent_workspaces, self.notice = models, recent, ""
            if not self.injected_model:
                self.model = None
            return self.configuration()

    async def host_folders(self, path=None):
        if not self.settings.desktop_token:
            raise ValueError("Start Codi with scripts/start.sh once to enable folder selection")
        try:
            async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
                response = await client.get(
                    self.settings.desktop_url + "/folders",
                    params={"path": path} if path else {},
                    headers={"Authorization": "Bearer " + self.settings.desktop_token},
                )
                response.raise_for_status()
                return response.json()
        except Exception as error:
            raise ValueError(
                "Could not browse that folder. Check that the local Codi helper is running."
            ) from error

    async def desktop_status(self):
        if not self.settings.desktop_token:
            return {"status": "unavailable"}
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
                response = await client.get(
                    self.settings.desktop_url + "/status",
                    headers={"Authorization": "Bearer " + self.settings.desktop_token},
                )
                response.raise_for_status()
                result = response.json()
            if result.get("status") == "failed":
                with self.lock:
                    self.switching_project = False
            return result
        except Exception:
            return {"status": "unavailable"}

    async def connect_project(self, path):
        with self.lock:
            if self.active or self.switching_project:
                raise ValueError("Finish or stop the active task before changing workspace")
            if not self.settings.desktop_token:
                raise ValueError("Start Codi with scripts/start.sh once to enable project selection")
            self.switching_project = True
        try:
            async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
                response = await client.post(
                    self.settings.desktop_url + "/connect",
                    headers={"Authorization": "Bearer " + self.settings.desktop_token},
                    json={"path": path},
                )
                response.raise_for_status()
                result = response.json()
            if result.get("status") != "restarting":
                with self.lock:
                    self.switching_project = False
            return result
        except Exception as error:
            with self.lock:
                self.switching_project = False
            raise ValueError(
                "Could not connect that folder. Check that the local Codi helper is running."
            ) from error

    def model_for_step(self, run_id):
        with self.lock:
            settings = self.settings
            if self.model is None:
                self.model = make_model(settings)
            model = self.model
            context = self.context(settings)
            row = self.store.get(run_id)
            if row["context"] != context:
                self.store.event(
                    run_id,
                    "model_switch",
                    {
                        "provider": settings.provider,
                        "model": settings.model,
                    },
                )
                self.store.update(run_id, context=context)
            return model, settings

    def local_models(self, base_url):
        # Native local API; never forward the Codi bearer token or a provider credential.
        try:
            with httpx.Client(timeout=3, trust_env=False, follow_redirects=False) as client:
                response = client.get(base_url + "/api/tags")
                response.raise_for_status()
                models = sorted(
                    {m["name"] for m in response.json().get("models", []) if isinstance(m.get("name"), str)}
                )
            return {"models": models, "reachable": True, "error": ""}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return {
                "models": [],
                "reachable": False,
                "error": "Ollama is not reachable at this address. Start Ollama, then refresh.",
            }

    def discover_models(self, connection):
        if connection.provider == "ollama":
            return self.local_models(connection.ollama_base_url)
        with self.lock:
            key = connection.api_key or getattr(self.settings, connection.provider + "_api_key")
        label = "Gemini" if connection.provider == "gemini" else "OpenAI"
        if not key or not key.get_secret_value().strip():
            return {
                "models": [],
                "reachable": False,
                "error": f"Enter your {label} API key, then refresh models.",
            }
        try:
            names = []
            if connection.provider == "gemini":
                from google import genai
                from google.genai import types

                with genai.Client(
                    api_key=key.get_secret_value(), http_options=types.HttpOptions(timeout=10000)
                ) as client:
                    for count, model in enumerate(client.models.list()):
                        if count >= 200:
                            break
                        if model.name and "generateContent" in (model.supported_actions or []):
                            names.append(model.name.removeprefix("models/"))
            else:
                from openai import OpenAI

                with OpenAI(
                    api_key=key.get_secret_value(),
                    base_url=connection.base_url or None,
                    timeout=10,
                    max_retries=0,
                ) as client:
                    for count, model in enumerate(client.models.list()):
                        if count >= 200:
                            break
                        if not any(
                            word in model.id.lower()
                            for word in [
                                "embedding",
                                "tts",
                                "whisper",
                                "dall-e",
                                "image",
                                "audio",
                                "moderation",
                                "realtime",
                            ]
                        ):
                            names.append(model.id)
            return {"models": sorted(set(names)), "reachable": True, "error": ""}
        except Exception:
            # Provider exceptions can contain credential fragments. Do not echo them to the browser.
            return {
                "models": [],
                "reachable": False,
                "error": f"Could not load {label} models. Check the key and connection, or enter a model ID manually.",
            }

    def start(self, prompt):
        with self.lock:
            if self.locked() or self.switching_project:
                raise ValueError("Finish or stop the active task, or wait for the folder to reconnect")
            if not self.settings.model:
                raise ValueError("Choose a model first")
            if self.settings.provider != "ollama" and not getattr(
                self.settings, self.settings.provider + "_api_key"
            ):
                raise ValueError("Add the provider API key first")
            run_id = uuid.uuid4().hex
            self.store.create(run_id, prompt, self.context(self.settings))
            self.active = run_id
            self.control = RunControl(self.settings.run_timeout, request_timeout=self.settings.model_timeout)
            self.pool.submit(self.work, run_id, prompt)
            return run_id

    def ask(self, run_id, proposal):
        with self.condition:
            self.decision = None
            self.store.event(run_id, "approval", proposal)
            self.store.update(run_id, status="waiting_approval")
            while self.decision is None:
                if self.control.cancelled.is_set():
                    raise RunStopped()
                self.condition.wait(0.1)
            self.store.update(run_id, status="running")
            return self.decision

    def resume(self, run_id, approved):
        with self.condition:
            if (
                self.active != run_id
                or self.store.get(run_id)["status"] != "waiting_approval"
                or self.decision is not None
            ):
                raise ValueError("Task is not waiting for approval")
            self.decision = approved
            self.condition.notify_all()

    def cancel(self, run_id):
        with self.condition:
            if self.active != run_id:
                raise ValueError("Task is not active")
            self.control.cancelled.set()
            self.store.update(run_id, status="cancelling")
            self.condition.notify_all()

    def work(self, run_id, prompt):
        control = self.control
        control.activate()

        def emit(kind, data):
            if kind == "checkpoint":
                # File contents stay in the encrypted run record, not in the event stream.
                self.store.checkpoint(run_id, data)
                return
            if kind == "privacy" or data.get("sensitive"):
                self.store.update(run_id, sensitive=True)
            self.store.event(run_id, kind, data)

        try:
            workspace = self.make_workspace(self.settings.workspace)
            workspace.control = control
            if not self.injected_model:
                workspace.before_tests = lambda: (
                    release_ollama(self.settings) if self.settings.provider == "ollama" else None
                )
            result = run_agent(
                None,
                workspace,
                self.settings,
                prompt,
                lambda proposal: self.ask(run_id, proposal),
                emit,
                control,
                model_for_step=lambda: self.model_for_step(run_id),
            )
            control.check()
            self.store.update(run_id, **result)
        except RunStopped as failure:
            self.store.update(run_id, status=failure.status, result=str(failure))
        except Exception as failure:
            # Never echo provider exception text or credentials to browser/history.
            self.store.update(
                run_id,
                status="failed",
                error=type(failure).__name__ + ": Task failed. Check the model connection and try again.",
            )
        finally:
            control.close()
            with self.lock:
                self.store.update(run_id, active_seconds=control.active_seconds)
                row = self.store.get(run_id)
                if row["sensitive"]:
                    self.volatile[run_id] = (time.monotonic() + self.settings.private_result_ttl, row)
                    expiry = threading.Timer(
                        self.settings.private_result_ttl, lambda: self.volatile.pop(run_id, None)
                    )
                    expiry.daemon = True
                    expiry.start()
                self.store.finish(run_id)
                self.active = None
                self.control = None

    def get_run(self, run_id):
        row = self.store.get(run_id)
        if row is None:
            return None
        private = self.volatile.get(run_id)
        if private and time.monotonic() < private[0]:
            row.update({key: private[1][key] for key in ["prompt", "result", "error"]})
        checkpoints = row.pop("checkpoints", None) or []
        created = {}
        for checkpoint in checkpoints:
            created.setdefault(checkpoint["path"], checkpoint["before"] is None)
        row["changes"] = [{"path": path, "created": new} for path, new in created.items()]
        row["undone"] = bool(row.get("undone"))
        row["undoable"] = bool(created) and not row["undone"]
        return row

    def undo(self, run_id):
        """Restore every file this task edited, only if nothing changed them since. All or nothing."""
        with self.lock:
            if self.locked() or self.switching_project:
                raise ValueError("Finish or stop the active task before undoing changes")
            row = self.store.get(run_id)
            if row.get("undone"):
                raise ValueError("This task's changes were already undone")
            checkpoints = row.get("checkpoints") or []
            if not checkpoints:
                raise ValueError("This task has no changes to undo")
            context = row["context"]
            if context.get("host_project") != self.settings.host_project:
                raise ValueError("That project's folder is not connected")
            root = Path(context["workspace"])
            self.validate_root(root)
            workspace = self.make_workspace(root)
            original, latest = {}, {}
            for checkpoint in checkpoints:
                original.setdefault(checkpoint["path"], checkpoint["before"])
                latest[checkpoint["path"]] = checkpoint["after"]
            conflicts = [path for path, after in latest.items() if workspace.fingerprint(path) != after]
            if conflicts:
                raise ValueError(
                    "These files changed after Codi edited them, so nothing was undone: " + ", ".join(conflicts)
                )
            for path, before in original.items():
                if before is None:
                    workspace.delete_file(path)
                else:
                    workspace.write_file(path, before)
            files = sorted(original)
            self.store.update(run_id, undone=True)
            self.store.event(run_id, "undo", {"files": files})
            self.store.save(run_id)
            return files

    def list_runs(self):
        return [self.get_run(row["id"]) for row in self.store.list()]

    def forget(self, run_id):
        with self.lock:
            if self.active == run_id:
                raise ValueError("Stop the task before deleting it")
            self.volatile.pop(run_id, None)
            self.store.delete(run_id)

    def close(self):
        with self.condition:
            if self.control:
                self.control.cancelled.set()
                self.condition.notify_all()
        self.pool.shutdown(wait=True)
        self.volatile.clear()
