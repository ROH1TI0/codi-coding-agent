class Router:
    def __init__(self):
        self.routes = {}

    def add(self, path, handler, methods=("GET",)):
        table = self.routes.setdefault(path, {})
        for method in methods:
            table[method.upper()] = handler

    def dispatch(self, path, method="GET"):
        table = self.routes.get(path)
        if table is None:
            return 404, "Not Found"
        handler = table.get(method.upper())
        if handler is None:
            return 405, "Method Not Allowed"
        return 200, handler()
