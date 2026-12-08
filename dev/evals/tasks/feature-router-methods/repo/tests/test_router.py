from router import Router


def test_get():
    router = Router()
    router.add("/health", lambda: "ok")
    assert router.dispatch("/health") == (200, "ok")
    assert router.dispatch("/missing") == (404, "Not Found")
