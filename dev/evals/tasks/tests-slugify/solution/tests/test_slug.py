from slug import slugify


def test_slugify():
    assert slugify("Hello, World!") == "hello-world"
    assert slugify("  --Trim me--  ") == "trim-me"
    assert slugify("a   b") == "a-b"
    assert slugify("") == ""
