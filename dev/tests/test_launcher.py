import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
REAL_DOCKER = shutil.which("docker")


def fixture(tmp_path, active=False):
    repo = tmp_path / "codi"
    (repo / "scripts").mkdir(parents=True)
    for name in ["start.sh", "common.sh", "choose-project.applescript"]:
        shutil.copy2(ROOT / "scripts" / name, repo / "scripts" / name)
    # The launcher starts the desktop companion; mock it to avoid opening a host listener.
    (repo / "scripts/desktop.py").write_text(
        "from pathlib import Path\np=Path('.codi/desktop-token'); p.write_text('fixture-desktop')\n"
    )
    shutil.copy2(ROOT / ".env.example", repo / ".env.example")
    (repo / ".env").write_text(
        "CODI_API_TOKEN=app-fixture\nCODI_RUNNER_TOKEN=runner-fixture\nGEMINI_API_KEY=keep-this-fixture\n"
    )
    commands = tmp_path / "commands"
    commands.mkdir()
    docker = commands / "docker"
    docker.write_text("""#!/bin/sh
printf '%s\\n' "$*" >> "$DOCKER_LOG"
case "$1" in
 ps) if [ "${TEST_ACTIVE:-}" = 1 ]; then echo fake-container; fi ;;
 exec) echo 'task active' >&2; exit 1 ;;
esac
""")
    docker.chmod(0o755)
    for name, body in [("uname", "echo Darwin"), ("osascript", "echo cancelled >&2; exit 1")]:
        p = commands / name
        p.write_text("#!/bin/sh\n" + body + "\n")
        p.chmod(0o755)
    env = {
        **os.environ,
        "PATH": str(commands) + os.pathsep + os.environ["PATH"],
        "DOCKER_LOG": str(tmp_path / "docker.log"),
        "TEST_ACTIVE": "1" if active else "",
    }
    return repo, env


def launch(repo, env, *args):
    return subprocess.run(
        ["bash", str(repo / "scripts/start.sh"), *map(str, args)],
        cwd=repo,
        env=env,
        text=True,
        capture_output=True,
    )


def test_existing_folder_is_connected_without_copying_and_reused(tmp_path):
    repo, env = fixture(tmp_path)
    project = tmp_path / "existing O'Brien $HOME # project"
    project.mkdir()
    code = project / "main.py"
    code.write_text("value=1\n")
    result = launch(repo, env, project)
    assert result.returncode == 0, result.stderr
    values = dotenv_values(repo / ".env")
    assert values["CODI_PROJECT_DIR"] == str(project)
    assert values["CODI_PROJECT_NAME"] == project.name
    assert values["CODI_API_TOKEN"] == "app-fixture" and values["GEMINI_API_KEY"] == "keep-this-fixture"
    assert not (repo / "projects").exists() and code.read_text() == "value=1\n"
    assert (repo / ".codi/project-path").read_text().strip() == str(project)
    assert launch(repo, env).returncode == 0
    assert "compose up --build -d" in Path(env["DOCKER_LOG"]).read_text()


def test_cancelling_picker_leaves_existing_configuration_unchanged(tmp_path):
    repo, env = fixture(tmp_path)
    before = (repo / ".env").read_bytes()
    result = launch(repo, env, "--choose-project")
    assert result.returncode == 0 and "cancelled" in result.stdout
    assert (repo / ".env").read_bytes() == before
    assert not (repo / ".codi/project-path").exists()
    assert "compose up" not in Path(env["DOCKER_LOG"]).read_text()


def test_project_switch_does_not_interrupt_an_active_task(tmp_path):
    repo, env = fixture(tmp_path, True)
    before = (repo / ".env").read_bytes()
    project = tmp_path / "existing"
    project.mkdir()
    result = launch(repo, env, project)
    assert result.returncode != 0
    assert (repo / ".env").read_bytes() == before
    assert "compose up" not in Path(env["DOCKER_LOG"]).read_text()


@pytest.mark.skipif(
    REAL_DOCKER is None, reason="Docker CLI needed to check Compose interpolation; no daemon required"
)
@pytest.mark.parametrize(
    "name", ["normal project", "O'Brien $HOME # project", r"back\slash project", "project:colon"]
)
def test_compose_mount_path_round_trips_without_expansion(tmp_path, name):
    repo, env = fixture(tmp_path)
    project = tmp_path / name
    project.mkdir()
    assert launch(repo, env, project).returncode == 0
    shutil.copy2(ROOT / "compose.yaml", repo / "compose.yaml")
    result = subprocess.run(
        [REAL_DOCKER, "compose", "--project-directory", str(repo), "config", "--format", "json"],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    model = json.loads(result.stdout)
    mount = next(m for m in model["services"]["codi"]["volumes"] if m["target"].startswith("/workspaces/"))
    # Compose escapes literal $ when serializing its resolved model for later reuse.
    assert mount["source"].replace("$$", "$") == str(project)
    assert mount["target"].replace("$$", "$") == "/workspaces/" + name
    assert not mount["bind"]["create_host_path"]


def test_developer_commands_ignore_global_app_project_name(tmp_path):
    repo, env = fixture(tmp_path)
    app_config = (repo / ".env").read_bytes()
    (repo / "dev").mkdir()
    shutil.copy2(ROOT / "dev/run.sh", repo / "dev/run.sh")
    shutil.copy2(ROOT / "dev/.env.example", repo / "dev/.env.example")
    env["COMPOSE_PROJECT_NAME"] = "codi-simple"
    result = subprocess.run(
        ["bash", str(repo / "dev/run.sh"), "--mode", "smoke"], env=env, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    commands = [
        line for line in Path(env["DOCKER_LOG"]).read_text().splitlines() if line.startswith("compose ")
    ]
    assert commands and all("--project-name codi-simple-evals" in command for command in commands)
    assert commands[-1].endswith("down")
    assert (repo / ".env").read_bytes() == app_config
    assert not (repo / ".codi").exists()


def test_first_launch_uses_demo_so_project_can_be_chosen_from_ui(tmp_path):
    repo, env = fixture(tmp_path)
    demo = repo / "Calculator"
    demo.mkdir()
    result = launch(repo, env)
    assert result.returncode == 0, result.stderr
    assert dotenv_values(repo / ".env")["CODI_PROJECT_DIR"] == str(demo.resolve())
