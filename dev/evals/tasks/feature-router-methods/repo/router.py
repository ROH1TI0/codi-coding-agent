class Router:
    def __init__(self):
        self.routes = {}

    def add(self, path, handler):
        self.routes[path] = handler

    def dispatch(self, path):
        handler = self.routes.get(path)
        if handler is None:
            return 404, "Not Found"
        return 200, handler()
