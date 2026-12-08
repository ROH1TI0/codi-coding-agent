import json

from conftest import ScriptedModel, call
from langchain_core.messages import AIMessage

from codi.agent import run_agent
from codi.config import Settings
from codi.runtime import RunControl
from codi.tools import Workspace


def run(tmp_path, responses, approve=lambda proposal: True):
    events = []
    control = RunControl(60)
    control.activate()
    try:
        return run_agent(
            ScriptedModel(responses),
            Workspace(tmp_path),
            Settings(_env_file=None),
            "fix the source",
            approve,
            lambda kind, data: events.append((kind, data)),
            control,
        ), events
    finally:
        control.close()


def test_approved_edit_applies_directly_after_diff_review(tmp_path):
    (tmp_path / "main.py").write_text("value=1\n")
    approvals = []

    def approve(proposal):
        assert (tmp_path / "main.py").read_text() == "value=1\n"
        assert "-value=1" in proposal["actions"][0]["diff"]
        approvals.append(proposal)
        return True

    result, events = run(
        tmp_path,
        [
            call("replace_text", {"path": "main.py", "old": "value=1", "new": "value=2"}),
            AIMessage(content="done"),
        ],
        approve,
    )
    assert result["status"] == "completed" and len(approvals) == 1
    assert (tmp_path / "main.py").read_text() == "value=2\n"


def test_each_sensitive_read_requires_a_separate_approval(tmp_path):
    (tmp_path / "notes.md").write_text("private document marker")
    approvals = []

    def approve(proposal):
        assert "private document marker" not in json.dumps(proposal)
        approvals.append(proposal)
        return True

    run(
        tmp_path,
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": str(i), "name": "read_file", "args": {"path": "notes.md"}} for i in range(2)
                ],
            ),
            AIMessage(content="done"),
        ],
        approve,
    )
    assert len(approvals) == 2 and all(len(a["actions"]) == 1 for a in approvals)


def test_denial_blocks_read_retry_with_different_arguments(tmp_path):
    (tmp_path / "notes.md").write_text("private marker")
    decisions = []

    def deny(proposal):
        decisions.append(proposal)
        return False

    result, events = run(
        tmp_path,
        [
            call("read_file", {"path": "notes.md"}),
            call("read_file", {"path": "notes.md", "start_line": 2}),
            AIMessage(content="done"),
        ],
        deny,
    )
    assert len(decisions) == 1
    assert "private marker" not in json.dumps(events)


def test_changed_file_cannot_use_stale_edit_approval(tmp_path):
    (tmp_path / "main.py").write_text("value=1\n")

    def approve(proposal):
        (tmp_path / "main.py").write_text("new user edit\n")
        return True

    run(
        tmp_path,
        [call("write_file", {"path": "main.py", "content": "value=2\n"}), AIMessage(content="done")],
        approve,
    )
    assert (tmp_path / "main.py").read_text() == "new user edit\n"


def test_source_with_secret_requires_consent_without_preview(tmp_path):
    private = 'password="a-long-private-password"'
    (tmp_path / "config.py").write_text(private)

    def approve(proposal):
        assert proposal["actions"][0]["sensitive"]
        assert private not in json.dumps(proposal)
        return False

    run(tmp_path, [call("read_file", {"path": "config.py"}), AIMessage(content="denied")], approve)


def test_external_tracing_is_disabled(tmp_path):
    from langsmith.run_helpers import get_tracing_context

    class Model(ScriptedModel):
        def invoke(self, messages):
            assert get_tracing_context()["enabled"] is False
            return AIMessage(content="done")

    control = RunControl(10)
    control.activate()
    try:
        run_agent(
            Model([]),
            Workspace(tmp_path),
            Settings(_env_file=None),
            "explain",
            lambda p: False,
            lambda *args: None,
            control,
        )
    finally:
        control.close()


def test_provider_text_blocks_are_displayed_as_plain_text(tmp_path):
    result, events = run(tmp_path, [AIMessage(content=[{"type": "text", "text": "Plain answer"}])])
    assert result["result"] == "Plain answer"
    assert next(data for kind, data in events if kind == "model")["content"] == "Plain answer"
