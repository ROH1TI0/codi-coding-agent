"""Undo restores approved edits safely; the event stream delivers events and ends; estimates calibrate."""

import json
from contextlib import contextmanager

from conftest import ScriptedModel, call
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from test_api import setup, wait

from codi.agent import calibrate
from codi.context import bounded_context


@contextmanager
def run_edits(tmp_path, responses):
    """Run a scripted task, approving every edit, and yield (project folder, client, run id)."""
    source, settings, app = setup(tmp_path, ScriptedModel(responses))
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer fixture-token"
        run_id = client.post("/api/runs", json={"prompt": "edit"}).json()["id"]
        edits = sum(1 for r in responses for c in r.tool_calls if c["name"] in {"write_file", "replace_text"})
        for _ in range(edits):
            wait(client, run_id, "waiting_approval")
            client.post(f"/api/runs/{run_id}/approval", json={"approved": True})
        wait(client, run_id, "completed")
        yield source, client, run_id


def test_undo_restores_modified_and_created_files(tmp_path):
    with run_edits(
        tmp_path,
        [
            call("write_file", {"path": "main.py", "content": "value=2\n"}, "a"),
            call("write_file", {"path": "main.py", "content": "value=3\n"}, "b"),
            call("write_file", {"path": "pkg/new.py", "content": "x = 1\n"}, "c"),
            AIMessage(content="done"),
        ],
    ) as (source, client, run_id):
        row = client.get(f"/api/runs/{run_id}").json()
        assert row["undoable"] and "checkpoints" not in row
        assert row["changes"] == [{"path": "main.py", "created": False}, {"path": "pkg/new.py", "created": True}]
        assert all(e["kind"] != "checkpoint" for e in client.get(f"/api/runs/{run_id}/events").json())
        result = client.post(f"/api/runs/{run_id}/undo", json={})
        assert result.json() == {"status": "undone", "files": ["main.py", "pkg/new.py"]}
        assert (source / "main.py").read_text() == "value=1\n"
        assert not (source / "pkg/new.py").exists()
        assert client.get(f"/api/runs/{run_id}").json()["undoable"] is False
        assert client.post(f"/api/runs/{run_id}/undo", json={}).status_code == 409


def test_undo_refuses_when_files_changed_afterwards(tmp_path):
    with run_edits(
        tmp_path,
        [call("write_file", {"path": "main.py", "content": "value=2\n"}), AIMessage(content="done")],
    ) as (source, client, run_id):
        (source / "main.py").write_text("value=99  # edited by hand\n")
        response = client.post(f"/api/runs/{run_id}/undo", json={})
        assert response.status_code == 409 and "main.py" in response.json()["detail"]
        assert (source / "main.py").read_text() == "value=99  # edited by hand\n"


def test_undo_without_changes_is_rejected(tmp_path):
    with run_edits(tmp_path, [AIMessage(content="nothing to change")]) as (source, client, run_id):
        assert client.get(f"/api/runs/{run_id}").json()["undoable"] is False
        assert client.post(f"/api/runs/{run_id}/undo", json={}).status_code == 409


def test_stream_delivers_events_and_ends(tmp_path):
    with run_edits(
        tmp_path,
        [call("list_files", {"directory": "."}), AIMessage(content="listed")],
    ) as (source, client, run_id):
        with client.stream("GET", f"/api/runs/{run_id}/stream") as response:
            assert response.headers["content-type"].startswith("text/event-stream")
            body = "".join(response.iter_text())
        blocks = [b for b in body.split("\n\n") if b.strip()]
        kinds = [json.loads(b.split("data: ", 1)[1])["kind"] for b in blocks if b.startswith("id:")]
        assert kinds[0] == "model" and "tool" in kinds
        assert any(b.startswith("event: run\n") and '"completed"' in b for b in blocks)
        assert blocks[-1].startswith("event: end")
        with client.stream("GET", f"/api/runs/{run_id}/stream?after=999") as response:
            assert "event: end" in "".join(response.iter_text())


def test_stream_requires_authentication(tmp_path):
    with run_edits(tmp_path, [AIMessage(content="ok")]) as (source, client, run_id):
        client.headers.pop("Authorization")
        assert client.get(f"/api/runs/{run_id}/stream").status_code == 401


def test_calibration_moves_toward_reported_tokens():
    assert calibrate(1.0, None, 1000) == 1.0
    assert calibrate(1.0, 2000, 1000) == 1.5
    assert calibrate(1.0, 100000, 1000) == 2.0  # bounded at 3x, smoothed
    assert calibrate(1.0, 100, 1000) == 0.75  # bounded at 0.5x, smoothed


def test_larger_scale_keeps_less_history():
    history = []
    for i in range(30):
        history.append(AIMessage(content="", tool_calls=[{"id": str(i), "name": "read_file", "args": {"path": "a.py"}}]))
        history.append(ToolMessage(content="x" * 600, tool_call_id=str(i)))
    messages = [HumanMessage(content="task"), *history]
    plain, _ = bounded_context("system", messages, 8000, 1024, scale=1.0)
    scaled, info = bounded_context("system", messages, 8000, 1024, scale=2.0)
    assert len(scaled) < len(plain) and info["context_trimmed"]


def test_ui_html_is_revalidated_and_assets_are_cached(tmp_path):
    ui = tmp_path / "ui"
    (ui / "assets").mkdir(parents=True)
    (ui / "index.html").write_text("<!doctype html><title>Codi</title>")
    (ui / "assets" / "index-abc123.js").write_text("console.log(1)")
    source, settings, app = setup(tmp_path, ScriptedModel([AIMessage(content="ok")]), ui_dir=ui)
    with TestClient(app) as client:
        assert client.get("/").headers["cache-control"] == "no-cache"
        assert "immutable" in client.get("/assets/index-abc123.js").headers["cache-control"]
