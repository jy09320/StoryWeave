"""Original, test-only passages licensed for the local integration suite."""

import json
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def passage(text="守塔人遇难。", name="守塔人", entity="keeper", section=3, version="1"):
    return dict(title="海灯纪", edition="小说版", location=f"haiden://novel/{section}#1",
                source_version=version, section=section, text=text, permission="test-only",
                entities={name: f"novel:{entity}"})


@contextmanager
def licensed_source():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.server.queries.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            time.sleep(self.server.delay)
            self.send_response(self.server.status)
            self.end_headers()
            try:
                self.wfile.write(json.dumps(self.server.hits).encode())
            except ConnectionError:
                pass  # A timed-out worker has already closed the connection.

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.queries = []
        server.status = 200
        server.delay = 0
        server.hits = [passage()]
        server.url = f"http://127.0.0.1:{server.server_port}/search"
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()
