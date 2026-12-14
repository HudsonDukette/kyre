#!/usr/bin/env python3
"""A tiny stand-in for llama-server, so the talk example can be tried without a
model. It answers /completion and /v1/chat/completions with fixed JSON.

    python3 tools/stub_model.py 8080
    ./talk "hello"
"""
import json
import sys
import http.server

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8080


class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(n)
        try:
            got = json.loads(body)
            asked = got["prompt"]
        except Exception:  # noqa: BLE001
            try:
                asked = got["messages"][-1]["content"]
            except Exception:  # noqa: BLE001
                asked = "?"
        if self.path.startswith("/v1/chat"):
            out = {"choices": [{"message": {"role": "assistant",
                                            "content": "stub reply to: " + asked}}]}
        else:
            out = {"content": "stub reply to: " + asked, "stop": True}
        raw = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print("stub model on http://127.0.0.1:%d" % PORT, flush=True)
    http.server.HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
