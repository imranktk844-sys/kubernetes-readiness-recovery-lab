"""Small learning service with separately observable liveness/readiness."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import json

def make_handler(marker: Path):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            ready = marker.is_file()
            if self.path == "/healthz":
                status, body = 200, {"alive": True}
            elif self.path == "/readyz":
                status, body = (200 if ready else 503), {"ready": ready}
            elif self.path == "/":
                status, body = (200 if ready else 503), {"serving": ready}
            else:
                status, body = 404, {"error": "not found"}
            data = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def log_message(self, *_args):
            pass
    return Handler

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--marker", type=Path, default=Path("/state/ready"))
    args = parser.parse_args()
    args.marker.touch(exist_ok=True)
    with ThreadingHTTPServer((args.bind, args.port), make_handler(args.marker)) as server:
        server.serve_forever()

if __name__ == "__main__":
    main()
