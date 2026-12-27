"""Shared interface for the terminal, the browser and headless evaluation."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from time import perf_counter

from model import synthesize

ROOT = Path(__file__).resolve().parent


def run(name, port, examples, engine, configure, evaluate):
    parser = argparse.ArgumentParser(description=name)
    parser.add_argument("mode", choices=["ask", "serve", "evaluate"], nargs="?", default="ask")
    parser.add_argument("question", nargs="?", default=examples[0])
    parser.add_argument("--port", type=int, default=port)
    parser.add_argument("--model", help="Local chat model ID, optional")
    configure(parser)
    args = parser.parse_args()
    if args.mode == "evaluate":
        return print(json.dumps(evaluate(), indent=2, ensure_ascii=False))
    query = engine(args)

    def answer(question):
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 480:
            raise ValueError("Provide a question of 1 to 480 characters")
        start = perf_counter()
        result = synthesize(question, query(question.strip()), args.model)
        result["duration_ms"] = round((perf_counter() - start) * 1000, 2)
        return result

    if args.mode == "ask":
        return print(json.dumps(answer(args.question), indent=2, ensure_ascii=False))

    class Handler(BaseHTTPRequestHandler):
        def reply(self, obj, code=200, html=False):
            data = obj if html else json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            hosts = {f"{host}:{self.server.server_port}" for host in ("localhost", "127.0.0.1")}
            return (self.headers.get("Host") in hosts and
                    self.headers.get("Origin") in {None, *("http://" + h for h in hosts)})

        def do_GET(self):
            if not self.allowed():
                return self.reply({"error": "Loopback only"}, 403)
            if self.path == "/":
                return self.reply((ROOT / "index.html").read_bytes(), html=True)
            if self.path == "/examples":
                return self.reply(examples)
            return self.reply({"error": "Unknown route"}, 404)

        def do_POST(self):
            if not self.allowed() or self.path != "/ask":
                return self.reply({"error": "Invalid origin or route"}, 403)
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 4096 or self.headers.get_content_type() != "application/json":
                    raise ValueError
                payload = json.loads(self.rfile.read(size))
                result = answer(payload["question"])
            except (TypeError, KeyError, ValueError, RecursionError):
                return self.reply({"error": "Expected JSON with a question of 1 to 480 characters"}, 400)
            except Exception:
                return self.reply({"error": "Query failed. Check local services and data."}, 500)
            self.reply(result)

        def log_message(self, *args):
            pass  # Keep questions and paths out of access logs.

    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"{name} ready at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
