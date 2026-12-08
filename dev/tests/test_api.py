import asyncio
import json
import time

import pytest
from conftest import ScriptedModel, call
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from codi.api import create_app
from codi.config import Settings


def setup(tmp_path, model, **values):
    source = tmp_path / "project"
    source.mkdir()
    (source / "main.py").write_text("value=1\n")
    settings = Settings(
        _env_file=None,
        workspace=source,
        data_dir=tmp_path / "state",
        model="fixture",
        api_token="fixture-token",
        **values,
    )
    return source, settings, create_app(settings, model)


def wait(client, run_id, status):
    for i in range(500):
        row = client.get("/api/runs/" + run_id).json()
        if row["status"] == status and (
            status == "waiting_approval" or not client.app.state.service.locked()
        ):
            return row
        time.sleep(0.01)
    pytest.fail(str(row))


def test_authentication_selection_and_direct_edit(tmp_path):
    source, settings, app = setup(
        tmp_path,
        ScriptedModel(
            [call("write_file", {"path": "main.py", "content": "value=2\n"}), AIMessage(content="done")]
        ),
    )
    with TestClient(app) as client:
        assert client.get("/api/config").status_code == 401
        client.headers["Authorization"] = "Bearer fixture-token"
        assert client.get("/api/config").json()["edition"] == "simple"
        run_id = client.post("/api/runs", json={"prompt": "fix"}).json()["id"]
        wait(client, run_id, "waiting_approval")
        assert (source / "main.py").read_text() == "value=1\n"
        assert client.post("/api/runs", json={"prompt": "another"}).status_code == 409
        client.post("/api/runs/" + run_id + "/approval", json={"approved": True})
        wait(client, run_id, "completed")
        assert (source / "main.py").read_text() == "value=2\n"
        assert client.post("/api/runs/" + run_id + "/forget", json={}).status_code == 200
        assert client.get("/api/runs/" + run_id).status_code == 404


def test_cancel_waiting_and_native_async_request(tmp_path):
    class Model:
        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages):
            await asyncio.sleep(60)

    source, settings, app = setup(tmp_path, Model())
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        run_id = client.post("/api/runs", json={"prompt": "wait"}).json()["id"]
        time.sleep(0.1)
        started = time.monotonic()
        client.post("/api/runs/" + run_id + "/cancel", json={})
        wait(client, run_id, "cancelled")
        assert time.monotonic() - started < 2


def test_waiting_approval_does_not_use_active_deadline(tmp_path):
    source, s, app = setup(
        tmp_path,
        ScriptedModel(
            [call("write_file", {"path": "main.py", "content": "value=2\n"}), AIMessage(content="done")]
        ),
        run_timeout=1,
    )
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        run_id = client.post("/api/runs", json={"prompt": "fix"}).json()["id"]
        wait(client, run_id, "waiting_approval")
        time.sleep(1.1)
        client.post("/api/runs/" + run_id + "/approval", json={"approved": True})
        wait(client, run_id, "completed")


def test_private_contents_not_retained_and_active_task_not_resumable_after_restart(tmp_path):
    marker = "private-document-marker"
    source, s, app = setup(
        tmp_path, ScriptedModel([call("read_file", {"path": "notes.md"}), AIMessage(content=marker)])
    )
    (source / "notes.md").write_text(marker)
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        run_id = client.post("/api/runs", json={"prompt": "read notes"}).json()["id"]
        wait(client, run_id, "waiting_approval")
        client.post("/api/runs/" + run_id + "/approval", json={"approved": True})
        wait(client, run_id, "completed")
        assert app.state.service.store.get(run_id)["result"] == "[Private result not saved]"
        assert marker.encode() not in next(s.data_dir.glob("*.json.enc")).read_bytes()
        assert marker not in json.dumps(client.get("/api/runs/" + run_id + "/events").json())
    with TestClient(create_app(s, ScriptedModel([]))) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        assert client.get("/api/runs/" + run_id).json()["result"] == "[Private result not saved]"


def test_workspace_and_provider_switching_is_private_and_persistent(tmp_path):
    source, s, app = setup(tmp_path, ScriptedModel([]))
    other = tmp_path / "other"
    other.mkdir()
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        choice = {
            "provider": "openai",
            "model": "fixture-cloud",
            "workspace": str(other),
            "api_key": "private-cloud-fixture",
        }
        response = client.post("/api/config", json=choice)
        assert response.status_code == 200 and "private-cloud-fixture" not in response.text
        assert "private-cloud-fixture" not in (s.data_dir / "preferences.json").read_text()
        choice.update(provider="ollama", model="local-fixture")
        choice.pop("api_key")
        assert client.post("/api/config", json=choice).status_code == 200
        assert client.get("/api/config").json()["workspace"] == str(other)
    with TestClient(create_app(s, ScriptedModel([]))) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        cfg = client.get("/api/config").json()
        assert cfg["model"] == "local-fixture" and cfg["workspace"] == str(other)


def test_docker_workspace_selection_cannot_escape_mount(tmp_path):
    source, s, app = setup(tmp_path, ScriptedModel([]), workspaces_root=tmp_path)
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        assert (
            client.post(
                "/api/config", json={"provider": "ollama", "model": "fixture", "workspace": "/tmp"}
            ).status_code
            == 422
        )
        assert client.get("/api/workspaces?path=/tmp").status_code == 422
        assert client.get("/api/tree?directory=../").status_code == 422
        assert "value=1" not in client.get("/api/tree").text


def test_stop_while_waiting_for_edit_approval_leaves_file_unchanged(tmp_path):
    source, settings, app = setup(
        tmp_path, ScriptedModel([call("write_file", {"path": "main.py", "content": "value=2\n"})])
    )
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        run_id = client.post("/api/runs", json={"prompt": "fix"}).json()["id"]
        wait(client, run_id, "waiting_approval")
        client.post("/api/runs/" + run_id + "/cancel", json={})
        wait(client, run_id, "cancelled")
        assert (source / "main.py").read_text() == "value=1\n"


def test_connected_host_folder_is_shown_and_old_project_tree_is_not_reused(tmp_path):
    source, settings, app = setup(
        tmp_path, ScriptedModel([AIMessage(content="done")]), host_project="/host/project-a"
    )
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        assert client.get("/api/config").json()["host_project"] == "/host/project-a"
        run_id = client.post("/api/runs", json={"prompt": "explain"}).json()["id"]
        wait(client, run_id, "completed")
    changed = settings.model_copy(update={"host_project": "/host/project-b"})
    with TestClient(create_app(changed, ScriptedModel([]))) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        assert client.get("/api/runs/" + run_id).status_code == 200
        assert client.get("/api/tree?run_id=" + run_id).status_code == 422
        assert client.get("/api/tree").status_code == 200


def test_model_choice_survives_connecting_a_different_project_root(tmp_path):
    source, settings, app = setup(
        tmp_path, ScriptedModel([]), workspaces_root=tmp_path / "project", host_project="/host/project-a"
    )
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        assert (
            client.post(
                "/api/config",
                json={"provider": "ollama", "model": "chosen-local-model", "workspace": str(source)},
            ).status_code
            == 200
        )
    second = tmp_path / "second"
    second.mkdir()
    changed = settings.model_copy(
        update={"workspace": second, "workspaces_root": second, "host_project": "/host/second", "model": ""}
    )
    with TestClient(create_app(changed, ScriptedModel([]))) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        config = client.get("/api/config").json()
        assert config["model"] == "chosen-local-model"
        assert config["workspace"] == str(second)
        assert config["recent_workspaces"] == []
