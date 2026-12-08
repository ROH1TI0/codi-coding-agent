from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_user_image_and_startup_do_not_include_or_launch_evals():
    dockerfile = (ROOT / "Dockerfile").read_text()
    startup = (ROOT / "scripts/start.sh").read_text()
    assert "COPY evals" not in dockerfile and "COPY dev" not in dockerfile
    assert "dev" in (ROOT / ".dockerignore").read_text().splitlines()
    assert "evals" not in startup


def test_developer_stack_does_not_mount_user_data_or_projects():
    compose = (ROOT / "dev/compose.yaml").read_text()
    assert "name: codi-simple-evals" in compose
    assert ".codi" not in compose and "/workspaces" not in compose
    assert "CODI_API_TOKEN" not in compose
    assert "./results:/results" in compose
