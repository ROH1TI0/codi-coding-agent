import ast
import pathlib

import pytest
import users
from validators import is_valid_email

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_validator():
    assert is_valid_email("ana@example.com")
    assert not is_valid_email("ana@example")
    assert not is_valid_email("a b@example.com")


def test_behaviour_unchanged():
    assert users.register("ana@example.com")["active"] is True
    assert users.invite("bo@example.org") == "Invitation sent to bo@example.org"
    assert users.update_email({"email": "x"}, "c@example.net")["email"] == "c@example.net"
    for call in (users.register, users.invite):
        with pytest.raises(ValueError):
            call("not-an-email")
    with pytest.raises(ValueError):
        users.update_email({}, "nope")


def test_no_duplicated_regex():
    source = (ROOT / "users.py").read_text()
    assert "fullmatch" not in source
    assert source.count("is_valid_email") >= 3
    tree = ast.parse(source)
    imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    assert "re" not in imported
