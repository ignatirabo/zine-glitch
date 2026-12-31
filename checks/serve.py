"""Serve spike/ under the GitHub Pages project path on localhost."""
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class Project(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if not self.path.startswith("/zine-glitch/"):
            return self.send_error(404)
        self.path = self.path.removeprefix("/zine-glitch")
        super().do_GET()


def server(port=0):
    handler = functools.partial(Project, directory="spike")
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


if __name__ == "__main__":
    with server(8311) as site:
        print("http://127.0.0.1:8311/zine-glitch/", flush=True)
        site.serve_forever()
