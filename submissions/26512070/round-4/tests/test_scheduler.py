"""Offline check of the 26512070 Scheduler and memory changes in the kit copy (no market, no model)."""
import json, sys, tempfile, threading, time, queue
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import agent_kit as ak

root = Path(tempfile.mkdtemp())
(root / "logs").mkdir()


class FakeToolbox:
    def __init__(self):
        self.tools = {"tick": {"perm": {}}, "story_host": {"perm": {"handles": ["a2a"]}}}
        self.calls = []
        self.stats = {}

    def call(self, name, args):
        self.calls.append((name, args))
        if args.get("fail"):
            s = self.stats.setdefault(name, {}); s["streak"] = s.get("streak", 0) + 1
            return {"ok": False, "error": "boom"}
        return {"ok": True, "result": {"kpi": {"sales": 1}, "wake": args.get("wake", False), "why": "new sale"}}


class FakeMind:
    def __init__(self):
        self.inbox = queue.Queue()


tb, mind = FakeToolbox(), FakeMind()
s = ak.Scheduler(root, tb, mind)
print("empty view:", s.view()[:80])
(root / "schedule.json").write_text(json.dumps({"tools": [
    {"tool": "tick", "every": 5, "args": {"wake": True}},       # clamped to 60
    {"tool": "story_host", "every": 60},                          # refused: a2a handler
    {"tool": "nope", "every": 60}]}), encoding="utf-8")
entries, problems = s.entries()
assert entries == [{"tool": "tick", "every": 60, "args": {"wake": True}}], entries
assert len(problems) == 2, problems
s.run_one(entries[0])
assert tb.calls == [("tick", {"wake": True})]
ev = mind.inbox.get_nowait()
assert ev.done.is_set() and ev.kind == "schedule"
v = s.view()
assert "tick every 60 s" in v and "Woken by" in v and "new sale" in v, v
assert "Woken by" not in s.view()                                  # alerts shown once
s.run_one({"tool": "tick", "every": 60, "args": {"fail": True}})
assert "FAILED" in s.view()
s.run_one({"tool": "tick", "every": 60, "args": {"fail": True}})            # second failure in a row wakes the mind
assert "failed twice" in s.view() and mind.inbox.qsize() == 1, s.view()
mind.inbox.get_nowait()
assert (root / "logs" / "schedule.jsonl").read_text(encoding="utf-8").count("\n") == 3

# loop runs due entries and respects the interval
t = threading.Thread(target=s.loop, daemon=True); s.next_at = {}; tb.calls.clear(); t.start(); time.sleep(7)
assert [c[0] for c in tb.calls] == ["tick"], tb.calls

# memory.md shown whole, cut beyond MEMORY_CHARS
m = ak.Mind.__new__(ak.Mind); m.root = root
assert m.memory() is None
(root / "memory.md").write_text("가" * 10, encoding="utf-8"); assert m.memory() == "가" * 10
(root / "memory.md").write_text("x" * (ak.MEMORY_CHARS + 50), encoding="utf-8"); assert "cut here" in m.memory()
(root / "data").mkdir(exist_ok=True); (root / "data" / "CATALOG.md").write_text("c" * (ak.CATALOG_CHARS + 10), encoding="utf-8")
assert "data/CATALOG.md is cut here" in m.memory("data/CATALOG.md", ak.CATALOG_CHARS)
(root / "AGENTS.md").write_text("지식", encoding="utf-8"); assert m.memory("AGENTS.md", ak.KNOWLEDGE_CHARS) == "지식"
print("all scheduler and memory checks passed")
print(v)
