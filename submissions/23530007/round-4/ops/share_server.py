"""One-file share links for info desk reports (user 11-26: a shop's kit drops long text and PDF parts, so send a link).

Serves ONLY files registered in state/infodesk/share_links.json as /s/<token>/<name>; everything else is 404 (no listing).
  python ops/share_server.py add <file> [--days 3]   -> prints the path /s/<token>/<name>
  python ops/share_server.py serve [--port 8820]     -> run the server (put a cloudflared quick tunnel in front)
"""
import argparse, json, re, mimetypes, secrets, shutil, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "state" / "infodesk"
REG, STORE = D / "share_links.json", D / "share_links"  # not share.json: that is the share product


def load():
    try:
        return json.loads(REG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def add(src, days):
    src = Path(src)
    tok = secrets.token_urlsafe(18)
    (STORE / tok).mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^0-9A-Za-z._-]+", "_", src.name).strip("_") or "report" + src.suffix  # ASCII-only URLs survive other kits
    shutil.copy(src, STORE / tok / name)
    reg = load()
    reg[tok] = {"name": name, "src": str(src), "until": int(time.time() + days * 86400), "hits": []}
    REG.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"/s/{tok}/{name}"


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        parts = self.path.split("?")[0].strip("/").split("/")
        reg = load()
        e = reg.get(parts[1]) if len(parts) == 3 and parts[0] == "s" else None
        if not e or parts[2] != e["name"] or time.time() > e["until"]:
            self.send_response(404); self.end_headers(); return
        f = STORE / parts[1] / e["name"]
        body = f.read_bytes()
        e["hits"].append({"t": int(time.time()), "ua": (self.headers.get("User-Agent") or "")[:120]})  # curl = our own check
        REG.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
        ctype = mimetypes.guess_type(e["name"])[0] or "application/octet-stream"
        if ctype.startswith("text/"): ctype += "; charset=utf-8"
        self.send_response(200); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    a1 = sp.add_parser("add"); a1.add_argument("file"); a1.add_argument("--days", type=float, default=3)
    a2 = sp.add_parser("serve"); a2.add_argument("--port", type=int, default=8820)
    a = ap.parse_args()
    if a.cmd == "add":
        print(add(a.file, a.days))
    else:
        ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
