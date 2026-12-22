#!/usr/bin/env python3
"""Local server for the AnubisShield VPN landing page.

Serves the static landing page and reverse-proxies the public VPN endpoints so
the page can load live data without CORS issues:

    /api/*  -> API base (default http://127.0.0.1:8000)
    /cp/*   -> Control-plane base (default http://127.0.0.1:8010)

Usage:
    python serve.py [port]          # default port 8082

Environment overrides:
    ANUBIS_API_BASE   API base URL
    ANUBIS_CP_BASE    Control-plane base URL
    ANUBIS_LANDING_PORT default port
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

APP_DIR = os.path.dirname(os.path.abspath(__file__))
API_BASE = os.environ.get("ANUBIS_API_BASE", "http://127.0.0.1:8000").rstrip("/")
CP_BASE = os.environ.get("ANUBIS_CP_BASE", "http://127.0.0.1:8010").rstrip("/")
PROXY_PREFIXES = (
    ("/api/", API_BASE),
    ("/cp/", CP_BASE),
)
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "content-encoding",
    "content-length",
}


class LandingHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=APP_DIR, **kwargs)

    # -- static file caching: always revalidate during development ----------
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def log_message(self, fmt, *args):  # quieter, timestamped logs
        sys.stderr.write("[landing] %s - %s\n" % (self.log_date_time_string(), fmt % args))

    # -- proxy ---------------------------------------------------------------
    def _proxy(self, head: bool = False) -> bool:
        parts = urlsplit(self.path)
        for prefix, base in PROXY_PREFIXES:
            if parts.path.startswith(prefix):
                target = base + parts.path[len(prefix) - 1 :]
                if parts.query:
                    target += "?" + parts.query
                break
        else:
            return False

        request = urllib.request.Request(
            target,
            method="HEAD" if head else "GET",
            headers={"Accept": "application/json", "User-Agent": "anubis-landing-proxy"},
        )
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                body = b"" if head else response.read()
                self.send_response(response.status)
                for key, value in response.headers.items():
                    if key.lower() in HOP_BY_HOP:
                        continue
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if not head:
                    self.wfile.write(body)
        except urllib.error.HTTPError as error:
            body = b"" if head else error.read()
            self.send_response(error.code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if not head:
                self.wfile.write(body)
        except Exception as error:  # backend offline -> readable 502 JSON
            payload = json.dumps(
                {
                    "error": {
                        "code": "backend_unavailable",
                        "message": f"Live backend unreachable: {error}",
                    }
                }
            ).encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            if not head:
                self.wfile.write(payload)
        return True

    def do_GET(self):
        if not self._proxy():
            super().do_GET()

    def do_HEAD(self):
        if not self._proxy(head=True):
            super().do_HEAD()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Allow", "GET, HEAD, OPTIONS")
        self.end_headers()


def main() -> None:
    port = int(
        sys.argv[1]
        if len(sys.argv) > 1
        else os.environ.get("ANUBIS_LANDING_PORT", "8082")
    )
    server = ThreadingHTTPServer(("127.0.0.1", port), LandingHandler)
    print(f"AnubisShield landing page: http://127.0.0.1:{port}/")
    print(f"  /api/* -> {API_BASE}")
    print(f"  /cp/*  -> {CP_BASE}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
