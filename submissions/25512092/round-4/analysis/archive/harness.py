import json, sys, shutil, subprocess, threading, base64
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
REF = Path(sys.argv[1]); S = Path(sys.argv[2]); RUNNER = Path(sys.argv[3])
root = S / "root"
class Signer(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["content-length"])))
        enc = lambda o: base64.urlsafe_b64encode(json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).decode().rstrip("=")
        res = {"result": enc({"alg": "EIP191", "typ": "JWT"}) + "." + enc(req["payload"]) + ".fakesig"} if req["op"] == "sign_jwt" else ({"result": "0x" + "0" * 64} if req["op"] == "pay" and req.get("testing") else {"error": "op " + req["op"]})
        b = json.dumps(res).encode(); self.send_response(200); self.send_header("content-type", "application/json"); self.end_headers(); self.wfile.write(b)
srv = HTTPServer(("127.0.0.1", 0), Signer); threading.Thread(target=srv.serve_forever, daemon=True).start()
for tool in sys.argv[4].split(","):
    d = S / "tools" / tool; shutil.rmtree(d, ignore_errors=True); shutil.copytree(REF / tool, d)
    req = {"args": {}, "market": "https://market.ourolabs.ai", "name": "choo-chu", "root": str(root), "shop_url": "https://example.test",
           "entities": ["shop"], "addresses": {"shop": "0x0"}, "tokens": {"shop": "offline"},
           "signer": f"http://127.0.0.1:{srv.server_port}", "cap": "c1"}
    p = subprocess.run([sys.executable, "-I", str(RUNNER), str(d), "test"], input=json.dumps(req), capture_output=True, text=True, encoding="utf-8", timeout=120)
    line = [l for l in p.stdout.splitlines() if l.startswith("@@forge-result@@ ")]
    out = json.loads(line[-1][len("@@forge-result@@ "):]) if line else {"ok": False, "error": p.stderr[-500:]}
    n = {f: len((REF / tool / f).read_text(encoding="utf-8")) for f in ("permission.yml", "logic.py", "test.py")}
    print(f"{tool}: {'PASS' if out.get('ok') else 'FAIL'} {out.get('error') or ''} | chars {n} total {sum(n.values())}")
    if not out.get("ok"): print(out.get("trace"))
print("root files after tests:", sorted(x.name for x in root.iterdir()))


