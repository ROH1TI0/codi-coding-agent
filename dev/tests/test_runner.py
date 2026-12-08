import pytest

from codi.runner import command
from codi.tools import Workspace


@pytest.mark.parametrize("target", ["../outside", "/etc/passwd", "-x", "bad\\path"])
def test_runner_rejects_escaping_or_option_targets(target):
    with pytest.raises(ValueError):
        command("pytest", target)


def test_tests_only_send_a_filtered_snapshot(tmp_path, monkeypatch):
    (tmp_path / "safe.py").write_text("value=1\n")
    (tmp_path / ".env").write_text("private-marker")
    calls = []

    def run(directory, *args):
        calls.append({p.name: p.read_text() for p in directory.iterdir()})
        return {"exit_code": 0, "output": "passed"}

    monkeypatch.setattr("codi.runner_client.run_snapshot", run)
    assert "passed" in Workspace(tmp_path, runner_url="http://fixture", runner_token="token").run_tests()
    assert calls == [{"safe.py": "value=1\n"}]


def test_unavailable_runner_has_a_bounded_startup_wait(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from codi.runner_client import run_snapshot

    (tmp_path / "safe.py").write_text("value=1\n")
    times = iter([0, 0, 31])
    monkeypatch.setattr("codi.runner_client.time", SimpleNamespace(monotonic=lambda: next(times)))

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, *args, **kwargs):
            return SimpleNamespace(status_code=503)

    async def no_wait(*args):
        pass

    monkeypatch.setattr("codi.runner_client.httpx.AsyncClient", lambda **kwargs: Client())
    monkeypatch.setattr("codi.runner_client.asyncio.sleep", no_wait)
    with pytest.raises(RuntimeError, match="unavailable"):
        run_snapshot(tmp_path, "http://fixture", "fixture-token")
