from tags import add_tag


def test_fresh_lists():
    assert add_tag("a") == ["a"]
    assert add_tag("b") == ["b"]


def test_input_not_modified():
    original = ["x"]
    assert add_tag("y", original) == ["x", "y"]
    assert original == ["x"]
    assert add_tag("x", original) == ["x"]
