"""Offline check of the 26512070 tool list change in the kit copy: each tool's state is visible, and the list
signature changes when a tool starts or stops failing (so the mind sees the list again within a run).

    python -B -X utf8 test_listing.py <path to the kit copy>
"""
import json, sys, tempfile, threading, time
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import agent_kit as ak

root = Path(tempfile.mkdtemp()); (root / "tools").mkdir(); (root / "logs").mkdir()
tb = ak.Toolbox.__new__(ak.Toolbox)
tb.root, tb.dir, tb.lock = root, root / "tools", threading.Lock()
tb.tools = {"tick": {"version": 2, "description": "routine", "perm": {"write": ["data/x.db"]}},
            "story_host": {"version": 13, "description": "a2a", "perm": {"handles": ["a2a"]}}}
tb.stats = {"tick": {"uses": 5, "fails": 2, "last": int(time.time()) - 120, "secs": 3.2, "streak": 2, "last_error": "timeout"}}
(root / "schedule.json").write_text(json.dumps({"tools": [{"tool": "tick", "every": 300}]}))
text = tb.listing()
for want in ("scheduled every 300 s", "writes: data/x.db", "FAILING NOW (2 in a row): timeout", "answers a2a by itself", "~3.2 s"):
    assert want in text, (want, text)
s1 = tb.signature(); tb.stats["tick"]["streak"] = 0
assert tb.signature() != s1
# long tools are read in pages
d = root / "tools" / "big"; d.mkdir()
(d / "permission.yml").write_text("name: big", encoding="utf-8"); (d / "test.py").write_text("x", encoding="utf-8")
src = "".join(f'    x{i} = "{i}"\n' for i in range(1500)) + "TAIL"    # quotes and newlines grow when JSON-escaped
(d / "logic.py").write_text(src, encoding="utf-8")
tb.tools["big"] = {"version": 1, "description": "", "perm": {}, "dir": d}
seen, off, pages = "", 0, 0
while True:   # every page fits the observation limit, and the pages together are the whole file
    p = tb.read("big", off); pages += 1
    assert len(json.dumps(p, ensure_ascii=False)) <= ak.OBS_LIMIT, len(json.dumps(p, ensure_ascii=False))
    seen += p["logic.py"]
    if "end of the file" in p["paging"]:
        break
    off = int(p["paging"].rsplit("offset: ", 1)[1].rstrip("}"))
assert seen == src and pages > 1, pages
assert tb.read("big", 0, "test.py")["test.py"] == "x"
print("tool list and paging checks passed")
