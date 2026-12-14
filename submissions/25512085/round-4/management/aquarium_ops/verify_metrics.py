"""Read-only checks on the Aquarium PC. Print only counts, timestamps and process IDs."""
from collections import defaultdict
import datetime
import hashlib
import http.client
import json
import sys
import time
from pathlib import Path

from release import P, R, K, W, A


def loopback(port, path, headers):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
    try:
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        assert response.status == 200, (port, response.status)
        return response.read()
    finally:
        conn.close()


def verify():
    stage = R/"metrics-1214"
    sys.path[:0] = [str(K),str(W),str(stage)]
    import metric_release as rel
    import harness_tool_linter as lint
    import harness_tool_router as router
    manifest = json.loads((stage/"deployed.json").read_bytes())
    url = P.parent/"home/miniapp-url.txt"
    assert manifest.pop("url_digest") == hashlib.sha256(url.read_bytes()).hexdigest()
    assert manifest.pop("url_mtime") == url.stat().st_mtime_ns
    shop = json.loads((P/"logs/mind-liveness.json").read_bytes())
    assert shop["pid"] == manifest.pop("shop_pid") and time.time()-shop["sampled_at"] < 60
    for path,digest in manifest.items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
    print("PASS unchanged URL and Shop PID",shop["pid"],"verified release files",len(manifest))
    health = json.loads(loopback(9016, "/health",
        {"X-Gonari-IPC":(P.parent/"gonari-ipc.key").read_text("ascii").strip()}))
    assert health["ok"] and health["pid"] != 29076
    print("PASS authenticated Gonari health, PID",health["pid"])
    headers = {"Cookie":"miniapp_access="+(P/".kit/app.key").read_text().strip()}
    page = loopback(8800,"/staff-chat/index.html",headers)
    assert page == (A/"staff-chat/index.html").read_bytes() and b'harnessMonitor' in page
    doc = json.loads(loopback(8800,"/market-control/proposals.json?t="+str(time.time_ns()),headers))
    h = doc["harness"]
    status = json.loads(loopback(8800,"/market-control/harness_status.json",headers))
    assert h == status and 0 <= time.time()-h["updated_at"] < 150
    print("PASS authenticated board, HTML and harness feed",datetime.datetime.fromtimestamp(h["updated_at"]))
    rel.check_modules(K)
    window=h["transition_window"]
    assert window["lines"]==2000
    path=P/"logs/react.jsonl"
    with path.open("rb") as stream:
        stream.seek(max(0,stream.seek(0,2)-(12<<20)))
        if stream.tell():
            stream.readline()
        logs=[json.loads(z) for z in stream if z.strip()]
    snapshot=[e for e in logs if e.get("ts",0)<=window["end"]][-window["lines"]:]
    assert snapshot[0]["ts"] == window["start"]
    pairs=defaultdict(list)
    prev=None
    for e in snapshot:
        act=e.get("action")
        if not isinstance(act,str) or act in ("sleep","reply","write_note"):
            prev=None
            continue
        if prev:
            pairs[prev+" -> "+act].append(e)
        prev=act
    top=sorted(pairs,key=lambda key:(-len(pairs[key]),key))[:8]
    assert [r["flow"] for r in h["transitions"]] == top
    for r in h["transitions"]:
        name=r["flow"].split(" -> ")[1]
        expected=lint.result_counts(pairs[r["flow"]],name)
        assert r["count"]==expected["calls"] and all(r[k]==v for k,v in expected.items())
        rel.check_rows(r)
    print("PASS all transitions recomputed via the linter using the same destination calls")
    for r in h["transitions"][:6]:
        print(r["flow"], {k:r[k] for k in ("ok","fail","measured","policy_blocked","rate_limited",
                                        "uncertain","unknown","bought","success_rate")})
    assert set(h["linter"]["runtime"])=={"sales_handler","supply_batch","shop_inventory"}
    for key,report in h["linter"]["runtime"].items():
        ptr=P/"tools/.active"/(key+".json")
        src=P/"tools"/key/"logic.py"
        if ptr.is_file():
            meta=json.loads(ptr.read_bytes())
            src=P/"tools/.versions"/key/meta["bundle_sha"]/"logic.py"
        subset=[e for e in snapshot[-400:] if e.get("action")==key and e["ts"]>=src.stat().st_mtime]
        assert report==lint.result_counts(subset,key)
        rel.check_rows(report)
        print("PASS 400-line linter",key,report)


if __name__ == "__main__":
    verify()
