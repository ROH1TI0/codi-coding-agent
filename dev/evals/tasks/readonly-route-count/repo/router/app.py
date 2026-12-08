from .matcher import match

ROUTES = {}


def route(pattern):
    def register(handler):
        ROUTES[pattern] = handler
        return handler

    return register


@route("/health")
def health():
    return "ok"


@route("/users/{name}")
def greet(name):
    return f"Hello, {name}"


@route("/files/{name}")
def show_file(name):
    return f"File: {name}"


# @route("/admin")
# def admin():
#     return "admin panel"


@route("/orders/{order_id}/items/{item_id}")
def order_item(order_id, item_id):
    return f"Order {order_id}, item {item_id}"


def dispatch(path):
    for pattern, handler in ROUTES.items():
        params = match(pattern, path)
        if params is not None:
            return handler(**params)
    return "404 Not Found"
