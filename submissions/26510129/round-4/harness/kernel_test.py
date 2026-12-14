# Offline test of the kit copy's Kernel (kit/agent_kit.py) with a fake toolbox. 12-14 20:31: ALL OK.
# Run: <kit venv python> harness/kernel_test.py kit <empty scratch dir with logs/>
import sys, json, time, threading
from pathlib import Path
sys.path.insert(0, sys.argv[1]); import agent_kit as k
root = Path(sys.argv[2])
k.mk.LOG_FILE = root / "logs" / "agent-kit.log"
calls = []
clock = {"opens_in": 40}
class TB:
    tools = {n: {} for n in ("forum_post","shop_ops_read","window_buyer","sales_requests_read","write_status","tool_maintenance")}
    def call(self, name, args):
        calls.append(name)
        if name == "forum_post": return {"ok": True, "result": {"text": "post"}}
        if name == "shop_ops_read":
            o = clock["opens_in"]
            return {"ok": True, "result": {"restock": {"open": o <= 0, "opens_in_seconds": o, "closes_in_seconds": 170 if o <= 0 else o + 180}}}
        if name == "window_buyer":
            n = calls.count("window_buyer")
            return {"ok": True, "result": {"bought": [{"sku": "x"}] if n < 3 else [], "still_needed": ["y"], "errors": []}}
        if name == "tool_maintenance": return {"ok": True, "result": {"tickets": [{"id": "repair:t@1"}], "open": 1}}
        return {"ok": True, "result": {}}
class M:
    def __init__(s): s.ev = []
    def step_log(s, e): calls.append(("log", e["action"], e.get("by")))
    def deliver(s, ev): s.ev.append(ev); return ev
m = M(); kern = k.Kernel(root, TB(), m)
kern.tick()                     # forum, read (opens in 40 -> next read in 28 s), tickets
print("tick1", [c for c in calls if isinstance(c, str)], "next_read in", round(kern.next_read - time.time()))
assert len(m.ev) == 1 and "repair:t@1" in m.ev[0].text
calls.clear(); clock["opens_in"] = 0; kern.next_read = 0
kern.tick()
print("tick2", [c for c in calls if isinstance(c, str)])
assert [c for c in calls if c == "window_buyer"] == ["window_buyer"] * 3, "3 buyer calls: bought, bought, nothing"
assert "sales_requests_read" in calls and "write_status" in calls and "forum_post" not in calls
# unconfirmed payment stops the window
calls.clear(); kern.next_read = 0
TB.call_orig = TB.call
def bad(self, name, args):
    calls.append(name)
    if name == "window_buyer": return {"ok": True, "result": {"bought": [{"sku": "x"}], "still_needed": ["y"], "errors": ["partial: 결제 또는 확정 결과 확인 필요"]}}
    return TB.call_orig(self, name, args)
TB.call = bad; kern.tick()
assert [c for c in calls if c == "window_buyer"] == ["window_buyer"], calls
# the Mind's call to a kernel tool is answered by the kernel
class FakeMind(k.Mind):
    def __init__(s): s.kernel = kern
print("answer", json.dumps(kern.answer("window_buyer"), ensure_ascii=False)[:200])
print("ALL OK")
