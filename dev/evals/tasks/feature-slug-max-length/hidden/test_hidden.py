from slug import slugify


def test_max_length():
    assert slugify("Hello brave new world", max_length=11) == "hello-brave"
    assert slugify("Hello brave new world", max_length=13) == "hello-brave"
    assert slugify("Hello brave new world", max_length=15) == "hello-brave-new"
    assert slugify("Supercalifragilistic word", max_length=5) == "super"
    assert slugify("short", max_length=50) == "short"
    assert slugify("Hello, World!") == "hello-world"
