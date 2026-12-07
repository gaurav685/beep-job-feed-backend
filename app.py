"""Stdlib-only HTTP API for the job feed: GET /health, GET /jobs."""
import json
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

from jobfeed.feed import load, search

JOBS = load()


def parse_bool(value):
    v = value.strip().lower()
    if v in ("true", "1", "yes", "on"):
        return True
    if v in ("false", "0", "no", "off"):
        return False
    raise ValueError(f"not a boolean: {value!r}")


def handle_request(method, raw_path):
    """Pure routing logic: (method, raw path+query) -> (status, body, extra_headers)."""
    if method not in ("GET", "HEAD"):
        return 405, {"error": "method not allowed"}, {"Allow": "GET, HEAD"}

    parts = urlsplit(raw_path)
    path = parts.path
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    params = parse_qs(parts.query, keep_blank_values=True)

    def first(name):
        values = params.get(name)
        return values[0] if values else None

    if path == "/health":
        return 200, {"status": "ok", "jobs_loaded": len(JOBS)}, {}

    if path == "":
        return 200, {
            "service": "beep-job-feed-backend",
            "endpoints": {"/health": "service status", "/jobs": "?city=&q=&fresher_only=true"},
        }, {}

    if path == "/jobs":
        city = first("city")
        role_contains = first("q")
        fresher_only_raw = first("fresher_only")
        if fresher_only_raw is None:
            fresher_only = True
        else:
            try:
                fresher_only = parse_bool(fresher_only_raw)
            except ValueError:
                return 400, {"error": "fresher_only must be one of true/false/1/0/yes/no"}, {}
        results = search(JOBS, city=city, role_contains=role_contains, fresher_only=fresher_only)
        return 200, results, {"X-Total-Count": str(len(results))}

    return 404, {"error": "not found", "path": path}, {}


class Handler(BaseHTTPRequestHandler):
    def _respond(self, send_body):
        try:
            status, body, extra_headers = handle_request(self.command, self.path)
        except Exception:
            traceback.print_exc(file=sys.stderr)
            status, body, extra_headers = 500, {"error": "internal server error"}, {}

        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        for key, value in extra_headers.items():
            self.send_header(key, value)
        self.end_headers()
        if send_body:
            self.wfile.write(payload)

    def do_GET(self):
        self._respond(send_body=True)

    def do_HEAD(self):
        self._respond(send_body=False)

    def do_POST(self):
        self._respond(send_body=True)

    def do_PUT(self):
        self._respond(send_body=True)

    def do_PATCH(self):
        self._respond(send_body=True)

    def do_DELETE(self):
        self._respond(send_body=True)

    def do_OPTIONS(self):
        self._respond(send_body=True)

    def log_message(self, format, *args):
        pass


def main():
    host = "0.0.0.0"
    port_raw = os.environ.get("PORT", "8000")
    try:
        port = int(port_raw)
    except ValueError:
        print(f"Invalid PORT: {port_raw!r} is not an integer", file=sys.stderr)
        sys.exit(1)

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
