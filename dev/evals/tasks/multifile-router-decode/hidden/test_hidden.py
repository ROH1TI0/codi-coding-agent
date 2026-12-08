from router.app import dispatch
from router.matcher import match


def test_decoding():
    assert dispatch("/users/Ana%20Ruiz") == "Hello, Ana Ruiz"
    assert match("/files/{name}", "/files/a%2Fb") == {"name": "a/b"}


def test_unchanged_behaviour():
    assert dispatch("/health") == "ok"
    assert dispatch("/orders/7/items/3") == "Order 7, item 3"
    assert dispatch("/nope") == "404 Not Found"
