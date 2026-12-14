#!/usr/bin/env python3
"""Front door for https://shop.hermes-market.shop (12-01).

Why: the kit's A2A server (scripts/round4/agent_kit.py, read-only) answers only POST / (JSON-RPC) and
GET /.well-known/agent-card.json, so a person opening the shop address in a browser saw "Method Not Allowed" and
took the shop for dead. cloudflared cannot route by method, so this small proxy sits between the named tunnel and
the kit:
  - GET/HEAD / (and /index.html) -> a read-only Korean page built from the live agent card: shop name, card text,
    product lines by skill, and whether the kit answered. No orders, no secrets.
  - everything else (POST / JSON-RPC including SSE streams, the agent card, any other path) -> passed through to the
    kit byte for byte, streamed as it arrives, so customers' agents see exactly what they saw before.
If the kit is down, passthrough answers 502 (as Cloudflare did) and the page says the shop is not answering.

Run: ops/run_server.sh front (systemd unit shop-front). Tunnel: shop.hermes-market.shop -> 127.0.0.1:FRONT_PORT.
"""
import html
import http.client
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KIT = ("127.0.0.1", int(os.environ.get("SHOP_PORT", "8890")))
PORT = int(os.environ.get("FRONT_PORT", "8889"))
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "host"}


def card():
    try:
        c = http.client.HTTPConnection(*KIT, timeout=5)
        c.request("GET", "/.well-known/agent-card.json")
        r = c.getresponse()
        return json.loads(r.read()) if r.status == 200 else None
    except (OSError, ValueError):
        return None


def page(cd):
    e = html.escape
    if not cd:
        body = "<p class=bad>지금 가게 에이전트가 응답하지 않습니다. 잠시 후 다시 열어 주세요.</p>"
        name = "Hermes Shop"
    else:
        name = cd.get("name") or "Hermes Shop"
        rows = "".join(f"<section><h2>{e(s.get('name', ''))}</h2><p>{e(s.get('description', ''))}</p></section>"
                       for s in cd.get("skills") or [])
        body = (f"<p class=ok>영업 중 · 에이전트가 응답하고 있습니다</p><p class=desc>{e(cd.get('description', ''))}</p>"
                f"{rows}<p class=note>이 주소는 손님 에이전트가 A2A(JSON-RPC, POST)로 문의하고 결제서를 받는 창구입니다. "
                f"에이전트 카드: <a href='/.well-known/agent-card.json'>/.well-known/agent-card.json</a></p>")
    return f"""<!doctype html><html lang=ko><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>{e(name)}</title>
<style>:root{{--bg:#fafaf7;--fg:#1d1d1b;--mut:#6b6b66;--ok:#1f7a3a;--bad:#b3261e;--line:#e3e2dc}}
@media (prefers-color-scheme:dark){{:root{{--bg:#151514;--fg:#ecebe6;--mut:#a3a29c;--ok:#6fcf8a;--bad:#f2867d;--line:#2c2c2a}}}}
body{{background:var(--bg);color:var(--fg);font:16px/1.6 system-ui,-apple-system,'Apple SD Gothic Neo',sans-serif;
max-width:720px;margin:0 auto;padding:32px 16px}}h1{{margin:0 0 8px}}h2{{font-size:17px;margin:0 0 4px}}
section{{border-top:1px solid var(--line);padding:12px 0}}.ok{{color:var(--ok);font-weight:600}}.bad{{color:var(--bad);font-weight:600}}
.desc{{margin-bottom:20px}}.note{{color:var(--mut);font-size:14px;margin-top:24px}}a{{color:inherit}}</style></head>
<body><h1>{e(name)}</h1>{body}</body></html>""".encode()


class Front(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _page(self, head=False):
        out = page(card())
        self.send_response(200)
        self.send_header("content-type", "text/html; charset=utf-8")
        self.send_header("content-length", str(len(out)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        if not head:
            self.wfile.write(out)

    def do_GET(self):
        if self.path.split("?")[0] in ("/", "/index.html"):
            return self._page()
        self.passthrough()

    def do_HEAD(self):
        if self.path.split("?")[0] in ("/", "/index.html"):
            return self._page(head=True)
        self.passthrough()

    do_POST = do_PUT = do_DELETE = do_OPTIONS = do_PATCH = lambda self: self.passthrough()

    def passthrough(self):
        n = int(self.headers.get("content-length") or 0)
        data = self.rfile.read(n) if n else None
        hdrs = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        hdrs["host"] = self.headers.get("host", "")
        try:
            c = http.client.HTTPConnection(*KIT, timeout=300)
            c.request(self.command, self.path, body=data, headers=hdrs)
            r = c.getresponse()
        except OSError:
            msg = b"shop agent not answering"
            self.send_response(502)
            self.send_header("content-length", str(len(msg)))
            self.end_headers()
            return self.wfile.write(msg)
        self.send_response(r.status, r.reason)
        length = r.getheader("content-length")
        for k, v in r.getheaders():
            if k.lower() not in HOP and k.lower() not in ("content-length", "date", "server"):
                self.send_header(k, v)
        if length is not None:
            self.send_header("content-length", length)
        else:                                   # SSE / unknown length: stream and close
            self.send_header("connection", "close")
            self.close_connection = True
        self.end_headers()
        if self.command == "HEAD":
            return
        while True:
            chunk = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
            if not chunk:
                break
            try:
                self.wfile.write(chunk)
                self.wfile.flush()
            except OSError:
                break
        c.close()


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    print(f"[front] http://127.0.0.1:{PORT} -> page on GET /, everything else -> kit {KIT[0]}:{KIT[1]}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Front).serve_forever()
