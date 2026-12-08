"""Local-only access, in-task model handoff, and the narrow desktop bridge."""

import importlib.util
import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from conftest import ScriptedModel, call
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, ToolMessage
from test_api import setup, wait


def test_local_access_no_login_and_foreign_sites_cannot_use_it(tmp_path):
    _, _, app = setup(tmp_path, ScriptedModel([]), local_access=True)
    with TestClient(app, base_url="http://127.0.0.1:8001") as client:
        assert client.get("/api/config").status_code == 401
        client.headers["X-Codi-Local"] = "1"
        assert client.get("/api/config").status_code == 200
        assert client.get("/api/config", headers={"Origin": "http://127.0.0.1:8001"}).status_code == 200
        for origin in ["https://evil.example", "http://localhost:9999", "null"]:
            assert (
                client.post("/api/runs", json={"prompt": "read"}, headers={"Origin": origin}).status_code
                == 401
            )
        assert client.get("/api/config", headers={"Host": "attacker.example"}).status_code == 401
        assert client.get("/api/config", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 401
        assert (
            client.options(
                "/api/runs",
                headers={"Origin": "https://evil.example", "Access-Control-Request-Headers": "x-codi-local"},
            ).status_code
            == 405
        )


def test_model_switch_continues_same_task_and_workspace_stays_locked(tmp_path, monkeypatch):
    original = ScriptedModel([call("write_file", {"path": "main.py", "content": "value=2\n"})])

    class NextModel(ScriptedModel):
        def invoke(self, messages):
            assert any(isinstance(message, ToolMessage) for message in messages)
            return super().invoke(messages)

        # Runtime uses ainvoke when provided, so inspect its actual input too.
        async def ainvoke(self, messages):
            assert any(isinstance(message, ToolMessage) for message in messages)
            return AIMessage(content="continued on new provider")

    replacement = NextModel([])
    seen = []

    def make(settings):
        seen.append((settings.provider, settings.model))
        return original if settings.model == "fixture" else replacement

    monkeypatch.setattr("codi.service.make_model", make)
    source, _, app = setup(tmp_path, None)
    other = tmp_path / "other"
    other.mkdir()
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        run_id = client.post("/api/runs", json={"prompt": "change"}).json()["id"]
        wait(client, run_id, "waiting_approval")
        choice = {
            "provider": "openai",
            "model": "next-model",
            "workspace": str(other),
            "api_key": "fixture-private",
        }
        assert client.post("/api/config", json=choice).status_code == 409
        assert client.post("/api/desktop/project", json={"path": str(other)}).status_code == 409
        choice["workspace"] = str(source)
        assert client.post("/api/config", json=choice).status_code == 200
        assert client.get("/api/config").json()["locked"]
        client.post("/api/runs/" + run_id + "/approval", json={"approved": True})
        row = wait(client, run_id, "completed")
        assert row["result"] == "continued on new provider"
        assert row["context"]["model"] == "next-model"
        assert row["context"]["workspace"] == str(source)
        assert len(client.get("/api/runs").json()) == 1
        assert any(e["kind"] == "model_switch" for e in client.get("/api/runs/" + run_id + "/events").json())
        assert (source / "main.py").read_text() == "value=2\n"
    assert seen == [("ollama", "fixture"), ("openai", "next-model")]


def desktop_module():
    spec = importlib.util.spec_from_file_location("desktop_fixture", Path("scripts/desktop.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_desktop_bridge_lists_only_folders_and_authenticates_connect(tmp_path, monkeypatch):
    desktop = desktop_module()
    state = tmp_path / "state"
    state.mkdir()
    monkeypatch.setattr(desktop, "DATA", state)
    (state / "desktop-token").write_text("fixture-secret")
    project = tmp_path / "existing project"
    project.mkdir()
    (project / "src").mkdir()
    (project / ".private").mkdir()
    (project / "secrets.txt").write_text("private-marker-not-for-ui")
    (project / "link").symlink_to(state, target_is_directory=True)
    calls = []
    connected = threading.Event()

    def restart(path):
        calls.append(path)
        desktop.GUARD.release()
        connected.set()

    monkeypatch.setattr(desktop, "restart", restart)
    server = desktop.ThreadingHTTPServer(("127.0.0.1", 0), desktop.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    headers = {"Authorization": "Bearer fixture-secret"}

    def post(path, data, extra=headers):
        return urlopen(Request(url + path, data=json.dumps(data).encode(), headers=extra), timeout=2)

    try:
        for extra in [{}, {**headers, "Origin": "https://evil.example"}]:
            with pytest.raises(HTTPError) as error:
                post("/connect", {"path": str(project)}, extra)
            assert error.value.code == 401
        assert not calls
        from urllib.parse import quote

        result = json.load(
            urlopen(Request(url + "/folders?path=" + quote(str(project)), headers=headers), timeout=2)
        )
        assert result["folders"] == ["src"]
        assert "private-marker" not in json.dumps(result)
        for invalid in ["/", str(project / "secrets.txt"), str(project / ".private"), "relative"]:
            with pytest.raises(HTTPError) as error:
                post("/connect", {"path": invalid})
            assert error.value.code == 422
            assert not desktop.GUARD.locked()
        result = json.load(post("/connect", {"path": str(project)}))
        assert result["status"] == "restarting"
        assert connected.wait(1)
        assert calls == [project.resolve()]
        with pytest.raises(HTTPError) as error:
            post("/arbitrary", {})
        assert error.value.code == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
