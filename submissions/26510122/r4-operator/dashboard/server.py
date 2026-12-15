"""Loopback-only R4 dashboard; preserve all existing R3 dashboard routes."""
import argparse
import importlib.util
import json
import re
from pathlib import Path
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from collector import Collector, project

HERE = Path(__file__).resolve().parent
ALLOWED_HOURS = {1, 6, 24, 72}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def allowed_request(host, origin, fetch_site, allowed_hosts):
    try:
        authority = urlparse("//" + host)
        authority.port  # Reject malformed ports too.
        if (authority.hostname not in allowed_hosts or authority.username or authority.password
                or authority.path or authority.query or authority.fragment or fetch_site == "cross-site"):
            return False
        if origin:
            source = urlparse(origin)
            if source.scheme not in {"http", "https"} or source.netloc.lower() != host.lower():
                return False
        return True
    except ValueError:
        return False


def make_handler(operator, legacy_runtime, remote_hosts=()):
    legacy_path = Path(legacy_runtime) / "flow/operations/server.py"
    sys.path.insert(0, str(legacy_path.parent))
    spec = importlib.util.spec_from_file_location("legacy_dashboard", legacy_path)
    legacy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    legacy.local_runtime = Path(legacy_runtime)
    collector = Collector(operator)
    lock = threading.Lock()
    cache = {"data": None, "at": 0}
    allowed_hosts = LOCAL_HOSTS | set(remote_hosts)

    class Handler(legacy.Handler):
        def do_GET(self):
            route = urlparse(self.path)
            if not (route.path.startswith("/r4") or route.path in {"/api/r4/tracking","/api/r4/conversation"}):
                return super().do_GET()
            if not allowed_request(self.headers.get("Host", ""), self.headers.get("Origin"),
                                   self.headers.get("Sec-Fetch-Site"), allowed_hosts):
                return self.send_error(403)
            if route.path == "/api/r4/conversation":
                query=parse_qs(route.query);kind=query.get('kind',['customer'])[0];ident=query.get('id',[''])[0]
                if kind not in {'customer','referral'} or not re.fullmatch('[a-f0-9]{16}|[a-f0-9]{32}',ident):return self.send_error(400)
                try:
                    with lock:
                        if cache['data'] is None or time.monotonic()-cache['at']>=30:
                            cache['data']=collector.collect();cache['at']=time.monotonic()
                        dialogue=cache['data'].get('_conversations',{}).get(kind,{}).get(ident)
                    if dialogue is None:return self.send_error(404,'Conversation not available')
                    payload=json.dumps({'schema':'r4-conversation.v1',**dialogue},ensure_ascii=False,allow_nan=False).encode()
                    mime='application/json; charset=utf-8'
                except Exception:return self.send_error(503,'Conversation unavailable')
            elif route.path == "/api/r4/tracking":
                try:
                    hours = int(parse_qs(route.query).get("hours", ["24"])[0])
                    if hours not in ALLOWED_HOURS:
                        raise ValueError()
                except (ValueError, TypeError):
                    return self.send_error(400, "hours must be 1, 6, 24 or 72")
                try:
                    with lock:
                        if cache["data"] is None or time.monotonic() - cache["at"] >= 30:
                            cache["data"] = collector.collect()
                            cache["at"] = time.monotonic()
                        result = project(cache["data"], hours)
                    payload = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
                    mime = "application/json; charset=utf-8"
                except Exception:
                    # Error type, paths and raw financial evidence are not a client response.
                    return self.send_error(503, "R4 tracking unavailable; retry shortly")
            else:
                name = {"/r4": "index.html", "/r4/": "index.html", "/r4/index.html": "index.html",
                        "/r4/app.js": "app.js", "/r4/style.css": "style.css"}.get(route.path)
                if not name:
                    return self.send_error(404)
                payload = (HERE / name).read_bytes()
                mime = {"html": "text/html", "js": "text/javascript", "css": "text/css"}[name.rsplit(".", 1)[1]] + "; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(payload)

    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--operator", type=Path, required=True)
    parser.add_argument("--legacy-runtime", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--allow-host", action="append", default=[], help="Exact proxy hostname allowed for R4 routes; listener remains loopback-only")
    args = parser.parse_args()
    for host in args.allow_host:
        if not host or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789.-" for c in host.lower()):
            parser.error("--allow-host must be a hostname, without scheme, port or wildcard")
    handler = make_handler(args.operator.resolve(), args.legacy_runtime.resolve(), [h.lower() for h in args.allow_host])
    print(f"Local URL: http://localhost:{args.port}/r4", flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), handler).serve_forever()


if __name__ == "__main__":
    main()
