"""Serve only the static spike at its project path on loopback."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


class Site(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        route = urlsplit(path).path
        root = Path(__file__).resolve().parents[1] / "spike"
        if route.startswith("/zine-glitch/"):
            target = (root / (route[len("/zine-glitch/"):] or "index.html")).resolve()
            if root in target.parents and target.is_file():
                return str(target)
        return str(root / "404")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 8313), Site) as server:
        print("http://127.0.0.1:8313/zine-glitch/", flush=True)
        server.serve_forever()
