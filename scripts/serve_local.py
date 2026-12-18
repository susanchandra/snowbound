"""Run the deployed app locally against a LocalStore (no AWS unless you paste a new advisory).

    python -m scripts.serve_local [--store out/local_store] [--port 8780]
    then open http://127.0.0.1:8780/ (guest) and /operator (token: env SNOWBOUND_OPERATOR_TOKEN, default "local")
"""

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from src.api.handler import build_service, handle, lambda_extractor
from src.api.store import LocalStore


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", default="out/local_store")
    parser.add_argument("--port", type=int, default=8780)
    args = parser.parse_args()
    service = build_service(LocalStore(Path(args.store)), lambda_extractor(Path("out/extract/cache")))
    token = os.environ.get("SNOWBOUND_OPERATOR_TOKEN", "local")

    class H(BaseHTTPRequestHandler):
        def _go(self, method: str) -> None:
            path, _, query = self.path.partition("?")
            n = int(self.headers.get("Content-Length") or 0)
            event = {"requestContext": {"http": {"method": method}}, "rawPath": path, "rawQueryString": query,
                     "headers": dict(self.headers), "body": self.rfile.read(n).decode("utf-8") if n else ""}
            res = handle(event, service, token)
            body = res["body"].encode("utf-8")
            self.send_response(res["statusCode"])
            for k, v in res["headers"].items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            self._go("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._go("POST")

        def log_message(self, *a) -> None:
            pass

    print(f"http://127.0.0.1:{args.port}/   operator: /operator (token {'from env' if 'SNOWBOUND_OPERATOR_TOKEN' in os.environ else 'local'})")
    ThreadingHTTPServer(("127.0.0.1", args.port), H).serve_forever()


if __name__ == "__main__":
    main()
