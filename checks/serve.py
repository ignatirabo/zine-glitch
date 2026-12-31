"""Preview only the files in spike/ under the intended project prefix."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1] / "spike"


class Project(SimpleHTTPRequestHandler):
    extensions_map = {".wasm": "application/wasm", ".js": "text/javascript"}

    def translate_path(self, path):
        url = urlsplit(path).path
        name = url.removeprefix("/zine-glitch/") or "index.html"
        if url.startswith("/zine-glitch/") and name in {f.name for f in ROOT.iterdir() if f.is_file()}:
            return str(ROOT / name)
        return str(ROOT / ".missing")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 8312), Project) as server:
        print("http://127.0.0.1:8312/zine-glitch/", flush=True)
        server.serve_forever()
