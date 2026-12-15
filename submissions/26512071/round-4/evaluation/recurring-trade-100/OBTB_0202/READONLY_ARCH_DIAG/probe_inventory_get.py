"""Readonly probe: unauthenticated GETs only. No join/sign/POST. Records status + body shape (no secrets)."""
import json, sys, time, urllib.request, urllib.error
BASE = "https://market.ourolabs.ai"
out = {}
for path in ("/api/inventory", "/api/catalog"):
    req = urllib.request.Request(BASE + path, method="GET", headers={"user-agent": "readonly-diag"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            body = r.read(4000).decode("utf-8", "replace")
            out[path] = {"status": r.status, "body_prefix": body[:600]}
    except urllib.error.HTTPError as e:
        out[path] = {"status": e.code, "body_prefix": e.read(400).decode("utf-8", "replace")}
    except Exception as e:
        out[path] = {"error": repr(e)[:300]}
out["observed_at_unix"] = int(time.time())
print(json.dumps(out, ensure_ascii=False, indent=1))
