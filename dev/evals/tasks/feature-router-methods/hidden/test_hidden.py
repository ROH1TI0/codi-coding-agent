from router import Router


def test_methods():
    router = Router()
    router.add("/items", lambda: "list")
    router.add("/items", lambda: "created", methods=("POST",))
    router.add("/both", lambda: "both", methods=("get", "PUT"))
    assert router.dispatch("/items") == (200, "list")
    assert router.dispatch("/items", "post") == (200, "created")
    assert router.dispatch("/items", "DELETE") == (405, "Method Not Allowed")
    assert router.dispatch("/both", "put") == (200, "both")
    assert router.dispatch("/both", "GET") == (200, "both")
    assert router.dispatch("/nope", "POST") == (404, "Not Found")
