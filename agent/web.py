"""Read-only fixture dashboard and isolated mock call simulator, bound to loopback."""
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Timer

from .detail import ROOT
from .plan import audit, case_results, plan, simulate


def process(body, model=None):
    key, reply = body.get("key"), body.get("reply", "")
    if key is not None and (not isinstance(key, str) or len(key) > 30):
        raise ValueError("Invalid key")
    if not isinstance(reply, str) or len(reply) > 500:
        raise ValueError("Reply too long")
    return audit(simulate(key, reply.strip() if key else "", model))


def serve(model=None):
    class Handler(BaseHTTPRequestHandler):
        def send(self, payload, status=200, mime="application/json"):
            raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/":
                self.send((ROOT / "web/index.html").read_bytes(), mime="text/html")
            elif self.path == "/api/demo":
                self.send({"day": plan(), "cases": case_results(),
                           "mode": "Qwen 2.5 · 3B" if model else "Local rules"})
            else:
                self.send({}, 404)

        def do_POST(self):
            if self.path != "/api/call" or self.headers.get_content_type() != "application/json":
                return self.send({}, 400)
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 8192:
                    return self.send({}, 400)
                payload = json.loads(self.rfile.read(size))
                if not isinstance(payload, dict):
                    return self.send({}, 400)
                self.send(process(payload, model))
            except (ValueError, TypeError):
                self.send({"error": "Check the input or the model response."}, 400)
            except Exception:
                self.send({"error": "Extraction failed. Check Ollama or use local rules. No slot changed."}, 503)

    with ThreadingHTTPServer(("127.0.0.1", 8765), Handler) as server:
        url = "http://127.0.0.1:8765"
        print(f"Open {url}   •   Stop with Ctrl+C")
        Timer(1, webbrowser.open, args=(url,)).start()
        server.serve_forever()
