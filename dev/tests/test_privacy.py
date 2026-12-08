import json
import os

import pytest

from codi.privacy import SensitiveAccessRequired
from codi.tools import Workspace


@pytest.mark.parametrize(
    "name",
    [
        "notes.md",
        "customers.csv",
        "taxes.pdf",
        "records.json",
        "sheet.xlsx",
        ".env",
        "archive.zip",
        "photo.png",
    ],
)
def test_documents_require_permission_without_reading_bytes(tmp_path, name, monkeypatch):
    path = tmp_path / name
    path.write_text("private document content")
    ws = Workspace(tmp_path)
    monkeypatch.setattr(
        ws.privacy, "raw", lambda *a, **kw: pytest.fail("Document bytes read before approval")
    )
    review = ws.review_call("read_file", {"path": name})
    assert review["access"][0]["path"] == name
    assert "private document content" not in json.dumps(review)
    with pytest.raises(SensitiveAccessRequired):
        ws.read_file(name)


def test_permission_is_one_operation_and_cannot_be_replayed(tmp_path):
    (tmp_path / "notes.md").write_text("approved document")
    ws = Workspace(tmp_path)
    args = {"path": "notes.md"}
    review = ws.review_call("read_file", args)
    with ws.operation("read_file", args, review, True):
        assert "approved document" in ws.read_file(**args)
    with pytest.raises(SensitiveAccessRequired):
        ws.read_file(**args)
    with pytest.raises(ValueError, match="consumed"):
        with ws.operation("read_file", args, review, True):
            pass
    # A grant cannot be retargeted to another operation or another file.
    fresh = ws.review_call("read_file", args)
    with pytest.raises(ValueError, match="exact operation"):
        with ws.operation("read_file", {"path": "different.md"}, fresh, True):
            pass


def test_search_listing_and_diff_do_not_leak_protected_content(tmp_path):
    (tmp_path / "safe.py").write_text("x = 1\n")
    (tmp_path / "customer_records.md").write_text("hidden-business-marker")
    (tmp_path / "config.py").write_text('API_KEY="sk-' + "b" * 32 + '"')
    ws = Workspace(tmp_path)
    assert "safe.py" in ws.list_files()
    assert "customer_records" not in ws.list_files()
    assert "config.py" not in ws.list_files()
    assert "hidden-business-marker" not in ws.search("marker")
    assert "sk-" not in ws.search("API_KEY")
    with pytest.raises(SensitiveAccessRequired):
        ws.diff("customer_records.md", "replacement")


def test_custom_policy_only_adds_restrictions_and_cannot_be_edited_by_model(tmp_path):
    (tmp_path / "business.py").write_text("x = 1")
    (tmp_path / ".codi-protect").write_text("business.py\n!*.env\n")
    (tmp_path / ".env").write_text("do not disclose")
    ws = Workspace(tmp_path)
    for path in ["business.py", ".env"]:
        with pytest.raises(SensitiveAccessRequired):
            ws.read_file(path)
    with pytest.raises(ValueError):
        ws.write_file(".codi-protect", "")


def test_hardlinks_symlinks_and_special_files_cannot_bypass_privacy(tmp_path):
    external = tmp_path.parent / (tmp_path.name + "-outside.py")
    external.write_text("private outside content")
    os.link(external, tmp_path / "hard.py")
    (tmp_path / "link.py").symlink_to(external)
    os.mkfifo(tmp_path / "pipe.py")
    ws = Workspace(tmp_path)
    for path in ["hard.py", "link.py", "pipe.py"]:
        with pytest.raises((ValueError, OSError)):
            ws.read_file(path)


def test_filtered_sandbox_has_no_documents_or_embedded_secrets(tmp_path):
    (tmp_path / "main.py").write_text('print("safe")')
    (tmp_path / ".env").write_text("PRIVATE=not-for-the-container")
    (tmp_path / "notes.md").write_text("private notes")
    (tmp_path / "config.py").write_text('password="not-for-the-container"')
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("private repo data")
    ws = Workspace(tmp_path)
    with ws.execution_snapshot() as snapshot:
        assert snapshot != tmp_path
        assert (snapshot / "main.py").exists()
        for path in [".env", "notes.md", "config.py", ".git/config"]:
            assert not (snapshot / path).exists()


def test_test_run_grant_covers_only_explicit_files_and_expires(tmp_path):
    (tmp_path / "safe.py").write_text("x=1")
    (tmp_path / ".env").write_text("approved fixture")
    (tmp_path / ".env.other").write_text("not approved")
    ws = Workspace(tmp_path)
    args = {"target": ".", "sensitive_files": [".env"]}
    review = ws.review_call("run_tests", args)
    with ws.operation("run_tests", args, review, True):
        with ws.execution_snapshot() as snapshot:
            assert (snapshot / ".env").read_text() == "approved fixture"
            assert not (snapshot / ".env.other").exists()
    with ws.execution_snapshot() as snapshot:
        assert not (snapshot / ".env").exists()
    with pytest.raises(SensitiveAccessRequired):
        ws.run_tests(**args)
    with pytest.raises(ValueError, match="individual"):
        ws.review_call("run_tests", {"sensitive_files": ["."]})


def test_runtime_storage_is_never_agent_accessible_even_with_generic_name(tmp_path):
    storage = tmp_path / "private_store"
    storage.mkdir()
    (storage / "state.py").write_text("source-looking private history")
    ws = Workspace(tmp_path, protected_roots=[storage])
    with pytest.raises(ValueError, match="application storage"):
        ws.review_call("read_file", {"path": "private_store/state.py"})
    assert "private_store" not in ws.list_files()
    assert any(e["name"] == "private_store" and e["protected"] for e in ws.tree()["entries"])


def test_strict_workspace_rule_requires_permission_for_source_too(tmp_path):
    (tmp_path / ".codi-protect").write_text("*\n")
    (tmp_path / "ordinary.py").write_text("business_value = 42")
    ws = Workspace(tmp_path)
    with pytest.raises(SensitiveAccessRequired):
        ws.read_file("ordinary.py")
    args = {"path": "ordinary.py"}
    review = ws.review_call("read_file", args)
    with ws.operation("read_file", args, review, True):
        assert "business_value = 42" in ws.read_file("ordinary.py")
    with pytest.raises(SensitiveAccessRequired):
        ws.read_file("ordinary.py")


def test_source_edits_preserve_executable_permissions(tmp_path):
    path = tmp_path / "script.sh"
    path.write_text("echo old\n")
    path.chmod(0o755)
    Workspace(tmp_path).write_file("script.sh", "echo new\n")
    assert path.stat().st_mode & 0o777 == 0o755
