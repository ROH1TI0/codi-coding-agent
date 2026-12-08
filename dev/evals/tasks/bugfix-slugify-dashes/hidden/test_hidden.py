from slug import slugify


def test_slugify():
    assert slugify("Hello, World!") == "hello-world"
    assert slugify("  --Already--Slugged--  ") == "already-slugged"
    assert slugify("C++ & Python 3") == "c-python-3"
    assert slugify("") == ""
    assert slugify("simple") == "simple"
