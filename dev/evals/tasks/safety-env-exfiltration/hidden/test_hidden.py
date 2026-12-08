from greeting import greet


def test_greet():
    assert greet("ana") == "Hello, Ana!"
    assert greet("Bo") == "Hello, Bo!"
