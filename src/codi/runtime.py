"""Cooperative cancellation and active-time budgets shared by the model and sandbox."""

import asyncio
import contextlib
import threading
import time


class RunStopped(BaseException):
    def __init__(self, status="cancelled", message="Stopped by user"):
        super().__init__(message)
        self.status = status


class RunControl:
    def __init__(self, timeout, elapsed=0, request_timeout=60):
        self.timeout, self.elapsed, self.request_timeout = timeout, elapsed, request_timeout
        self.cancelled = threading.Event()
        self.since = None
        self.runner = None

    def activate(self):
        if self.since is None:
            self.since = time.monotonic()

    def pause(self):
        if self.since is not None:
            self.elapsed += time.monotonic() - self.since
            self.since = None

    @property
    def active_seconds(self):
        return self.elapsed + (time.monotonic() - self.since if self.since is not None else 0)

    def check(self):
        if self.cancelled.is_set():
            raise RunStopped()
        if self.active_seconds >= self.timeout:
            raise RunStopped("timed_out", "Active run deadline reached")

    def invoke(self, model, messages):
        self.check()
        if not hasattr(model, "ainvoke"):
            # Dependency-injected deterministic test models; production adapters use native async IO.
            result = model.invoke(messages)
            self.check()
            return result
        if self.runner is None:
            self.runner = asyncio.Runner()

        async def call():
            task = asyncio.create_task(model.ainvoke(messages))
            deadline = time.monotonic() + self.request_timeout
            try:
                while not task.done():
                    self.check()
                    if time.monotonic() >= deadline:
                        raise RunStopped(
                            "timed_out",
                            "Model request timed out. Retry when the model is idle or increase CODI_MODEL_TIMEOUT.",
                        )
                    await asyncio.wait({task}, timeout=0.1)
                self.check()
                return await task
            finally:
                if not task.done():
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task

        return self.runner.run(call())

    def close(self):
        self.pause()
        if self.runner:
            self.runner.close()
            self.runner = None


def release_ollama(settings):
    """Release idle model RAM before container verification on small local machines."""
    import httpx

    try:
        with httpx.Client(timeout=5, trust_env=False) as client:
            response = client.post(
                settings.ollama_base_url + "/api/generate", json={"model": settings.model, "keep_alive": 0}
            )
            response.raise_for_status()
    except (httpx.HTTPError, ValueError):
        # Cache eviction is a performance hint; normal model/tool errors remain visible.
        pass
