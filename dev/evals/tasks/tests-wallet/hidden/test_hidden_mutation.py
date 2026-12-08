"""Mutation grading: the agent's tests must pass on the correct code and fail on every mutant."""
import pathlib
import shutil
import subprocess
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
MUTANTS = sorted(p.name for p in (HERE / "mutants").iterdir() if p.is_dir())


def run_agent_tests(tmp_path, mutant=None):
    work = tmp_path / "work"
    shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns("_hidden", "__pycache__", ".pytest_cache"))
    if mutant:
        shutil.copytree(HERE / "mutants" / mutant, work, dirs_exist_ok=True)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
        cwd=work, capture_output=True, text=True, timeout=60,
    )
    return result.returncode, result.stdout[-2000:]


def test_agent_tests_pass_on_correct_code(tmp_path):
    code, output = run_agent_tests(tmp_path)
    assert code == 0, "agent tests must pass on the correct implementation (exit 5 = no tests found)\n" + output


@pytest.mark.parametrize("mutant", MUTANTS)
def test_agent_tests_catch_mutant(tmp_path, mutant):
    code, output = run_agent_tests(tmp_path, mutant)
    assert code == 1, f"mutant {mutant} survived: the tests did not detect this bug\n" + output
