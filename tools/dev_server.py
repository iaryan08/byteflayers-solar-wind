"""Local static server for testing the notebook under Pyodide (in-browser Python).

Serves the project folder on http://localhost:8765 and accepts PUT /put/<path>, writing the body
to notebooks/pyodide_run/<path>. Used because Windows Smart App Control blocks scikit-learn's
native files on this machine; Pyodide runs scikit-learn as WebAssembly instead.
"""
import http.server
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = (ROOT / "notebooks" / "pyodide_run").resolve()


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_PUT(self):
        if not self.path.startswith("/put/"):
            return self.send_error(404)
        target = (DEST / self.path[5:].lstrip("/")).resolve()
        if DEST not in target.parents:
            return self.send_error(403)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        self.send_response(201)
        self.end_headers()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8765))
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
