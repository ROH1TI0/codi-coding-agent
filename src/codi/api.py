import json
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import Configuration, ModelConnection, Settings
from .service import ConfigurationError, Service


class RunRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=16000)


class ProjectFolder(BaseModel):
    path: str = Field(min_length=1, max_length=4096)


class Decision(BaseModel):
    approved: bool


class UIFiles(StaticFiles):
    """Serve the built UI. HTML is always revalidated so a new version shows up on the next load;
    hashed assets under /assets can be cached forever."""

    def file_response(self, full_path, *args, **kwargs):
        response = super().file_response(full_path, *args, **kwargs)
        if str(full_path).endswith(".html"):
            response.headers["Cache-Control"] = "no-cache"
        elif "/assets/" in str(full_path):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def create_app(settings=None, model=None):
    settings = settings or Settings()
    if not settings.api_token or settings.api_token in {
        "replace-with-a-random-local-token",
        "GENERATE_APP_TOKEN",
    }:
        raise ValueError("Set CODI_API_TOKEN to a random token before starting")

    @asynccontextmanager
    async def lifespan(app):
        app.state.service = Service(settings, model)
        yield
        app.state.service.close()

    app = FastAPI(title="Codi", lifespan=lifespan)
    bearer = HTTPBearer(auto_error=False)

    def auth(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if settings.local_access:
            # No browser credential ceremony for the loopback-only personal profile.
            # Reject foreign origins and DNS rebinding; custom header prevents simple cross-site requests.
            host = request.url.hostname
            origin = request.headers.get("origin")
            allowed = host in {"localhost", "127.0.0.1", "::1"}
            if origin and origin != str(request.base_url).rstrip("/"):
                allowed = False
            if request.headers.get("sec-fetch-site") == "cross-site":
                allowed = False
            if allowed and request.headers.get("x-codi-local") == "1":
                return
        if credentials is None or not secrets.compare_digest(credentials.credentials, settings.api_token):
            raise HTTPException(401, "Invalid API token")

    def existing(run_id):
        row = app.state.service.get_run(run_id)
        if row is None:
            raise HTTPException(404, "Run not found")
        return row

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/config", dependencies=[Depends(auth)])
    def config():
        return app.state.service.configuration()

    @app.post("/api/config", dependencies=[Depends(auth)])
    def configure(body: Configuration):
        try:
            return app.state.service.configure(body)
        except ConfigurationError as e:
            raise HTTPException(422, str(e)) from e
        except ValueError as e:
            raise HTTPException(409, str(e)) from e

    @app.get("/api/desktop/folders", dependencies=[Depends(auth)])
    async def host_folders(path: str | None = Query(None, max_length=4096)):
        try:
            return await app.state.service.host_folders(path)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/api/desktop/status", dependencies=[Depends(auth)])
    async def desktop_status():
        return await app.state.service.desktop_status()

    @app.post("/api/desktop/project", dependencies=[Depends(auth)])
    async def connect_project(body: ProjectFolder):
        try:
            return await app.state.service.connect_project(body.path)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/api/models", dependencies=[Depends(auth)])
    def discover_models(body: ModelConnection):
        return app.state.service.discover_models(body)

    @app.get("/api/workspaces", dependencies=[Depends(auth)])
    def folders(path: str | None = Query(None, max_length=4096)):
        try:
            root = Path(path).expanduser().resolve(strict=True) if path else app.state.service.workspace.root
            scope = app.state.service.settings.workspaces_root
            if scope and not root.is_relative_to(scope.resolve()):
                raise ValueError("Choose a mounted workspace")
            if not root.is_dir():
                raise ValueError("Not a folder")
            children = []
            for child in root.iterdir():
                if child.name.startswith(".") or child.is_symlink():
                    continue
                if child.is_dir():
                    children.append(child.name)
            names = sorted(children, key=str.casefold)
            return {
                "path": str(root),
                "parent": str(root if scope and root == scope.resolve() else root.parent),
                "folders": names[:200],
                "truncated": len(names) > 200,
            }
        except (OSError, ValueError) as e:
            raise HTTPException(422, "Choose an existing, accessible folder") from e

    @app.get("/api/tree", dependencies=[Depends(auth)])
    def tree(
        directory: str = Query(".", max_length=4096),
        offset: int = Query(0, ge=0),
        limit: int = Query(200, ge=1, le=200),
        run_id: str | None = None,
    ):
        service = app.state.service
        try:
            workspace = service.workspace
            if run_id:
                context = existing(run_id)["context"]
                if context.get("host_project") != service.settings.host_project:
                    raise ValueError("That project's folder is not connected")
                root = Path(context["workspace"])
                service.validate_root(root)
                workspace = service.make_workspace(root)
            return workspace.tree(directory, offset, limit)
        except (ValueError, OSError) as error:
            raise HTTPException(
                422, "This folder is not connected. Use New task for the current project."
            ) from error

    @app.get("/api/runs", dependencies=[Depends(auth)])
    def runs():
        return app.state.service.list_runs()

    @app.post("/api/runs", status_code=202, dependencies=[Depends(auth)])
    def start(body: RunRequest):
        if not body.prompt.strip():
            raise HTTPException(422, "Prompt is empty")
        try:
            return {"id": app.state.service.start(body.prompt)}
        except ValueError as e:
            raise HTTPException(409, str(e)) from e

    @app.get("/api/runs/{run_id}", dependencies=[Depends(auth)])
    def get(run_id: str):
        return existing(run_id)

    @app.get("/api/runs/{run_id}/events", dependencies=[Depends(auth)])
    def events(run_id: str, after: int = Query(0, ge=0)):
        existing(run_id)
        return app.state.service.store.events(run_id, after)

    @app.get("/api/runs/{run_id}/stream", dependencies=[Depends(auth)])
    def stream(run_id: str, after: int = Query(0, ge=0)):
        """Server-sent events: new run events, run status changes, then `end` once the task settles."""
        existing(run_id)
        service = app.state.service

        def generate():
            cursor, last_run, last_beat = after, None, time.monotonic()
            while True:
                for event in service.store.events(run_id, cursor):
                    cursor = event["seq"]
                    yield f"id: {cursor}\nevent: run_event\ndata: {json.dumps(event)}\n\n"
                row = service.get_run(run_id)
                if row is None:
                    return
                if row != last_run:
                    last_run = row
                    yield f"event: run\ndata: {json.dumps(row)}\n\n"
                if row["status"] not in {"running", "waiting_approval", "cancelling"}:
                    if not service.store.events(run_id, cursor):
                        yield "event: end\ndata: {}\n\n"
                        return
                if time.monotonic() - last_beat > 15:
                    last_beat = time.monotonic()
                    yield ": keep-alive\n\n"
                time.sleep(0.2)

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/runs/{run_id}/undo", dependencies=[Depends(auth)])
    def undo(run_id: str):
        existing(run_id)
        try:
            return {"status": "undone", "files": app.state.service.undo(run_id)}
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/api/runs/{run_id}/approval", dependencies=[Depends(auth)])
    def approval(run_id: str, body: Decision):
        existing(run_id)
        try:
            app.state.service.resume(run_id, body.approved)
            return {"status": "running"}
        except ValueError as e:
            raise HTTPException(409, str(e)) from e

    @app.post("/api/runs/{run_id}/cancel", dependencies=[Depends(auth)])
    def cancel(run_id: str):
        existing(run_id)
        try:
            app.state.service.cancel(run_id)
            return {"status": "cancelling"}
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/api/runs/{run_id}/forget", dependencies=[Depends(auth)])
    def forget(run_id: str):
        existing(run_id)
        try:
            app.state.service.forget(run_id)
            return {"status": "deleted"}
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    # Production build served on the same origin, avoiding wildcard CORS.
    ui = settings.ui_dir.resolve()
    if ui.exists():
        app.mount("/", UIFiles(directory=ui, html=True), name="ui")
    return app
