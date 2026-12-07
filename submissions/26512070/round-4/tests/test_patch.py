"""Offline check of the 26512070 forge_tool patch mode in the kit copy: edits change an existing tool, each old text
must appear exactly once, and the result is a new version with a fresh forge record (the tool's own test run is
stubbed here; in the kit it runs in the sandbox as for any forge).

    python -B -X utf8 test_patch.py <path to the kit copy>
"""
import json, sys, tempfile, threading
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import agent_kit as ak

root = Path(tempfile.mkdtemp()); (root / "tools").mkdir(); (root / "logs").mkdir()
tb = ak.Toolbox.__new__(ak.Toolbox)
tb.root, tb.dir, tb.lock, tb.tools, tb.stats = root, root / "tools", threading.Lock(), {}, {}
tb.run = lambda name, mode, args=None, d=None: {"ok": True, "result": None}       # stub of the sandboxed test run

logic = "def run(args, kit):\n    price = 100\n    return {'price': price}\n"
test = "def test(run, kit):\n    assert run({}, kit)['price'] == 100\n"
r = tb.forge({"name": "pricing", "description": "prices", "permission": {"write": ["data/prices.json"]}, "logic": logic, "test": test})
assert r.get("test") == "passed" and tb.tools["pricing"]["version"] == 1, r

r = tb.forge({"name": "pricing", "edits": [{"file": "logic.py", "old": "price = 100", "new": "price = 90"},
                                           {"file": "test.py", "old": "== 100", "new": "== 90"}]})
assert r.get("test") == "passed" and tb.tools["pricing"]["version"] == 2, r
d = tb.tools["pricing"]["dir"]
assert "price = 90" in (d / "logic.py").read_text(encoding="utf-8")
assert "data/prices.json" in (d / "permission.yml").read_text(encoding="utf-8")      # permission kept
rec = json.loads((d / "forge.json").read_text(encoding="utf-8"))
assert rec["version"] == 2 and rec["sha256"]["logic.py"] == ak.sha(d / "logic.py")   # fresh forge record

assert "appears 0 times" in tb.forge({"name": "pricing", "edits": [{"old": "nope", "new": "x"}]})
assert "appears 3 times" in tb.forge({"name": "pricing", "edits": [{"old": "price", "new": "x"}]})   # 'price' is in 3 places
assert "not one" in tb.forge({"name": "other", "edits": [{"old": "a", "new": "b"}]})
assert tb.tools["pricing"]["version"] == 2                                            # failed edits change nothing
# a failed edit says which edits before it matched, and shows the file's closest line to copy
r = tb.forge({"name": "pricing", "edits": [{"old": "price = 90", "new": "price = 80"}, {"old": "return {'prise': price}", "new": "x"}]})
assert "edit 1" in r and "(0) matched" in r and "return {'price': price}" in r, r
assert tb.tools["pricing"]["version"] == 2
# a raw string with doubled backslashes (12-07 people_evidence) gets a warning; one backslash does not
bad = "import re\ndef run(args, kit):\n    return re.findall(r'(\\\\w+)\\\\s*\\\\(SKU', 'a (SKU')\n"
good = "import re\ndef run(args, kit):\n    return re.findall(r'(\\w+)\\s*\\(SKU', 'a (SKU')\n"
r = tb.forge({"name": "names", "description": "", "permission": {}, "logic": bad, "test": "def test(run, kit):\n    pass\n"})
assert "two backslashes" in r.get("warning", "") and "line 3" in r["warning"], r
r = tb.forge({"name": "names", "edits": [{"old": "r'(\\\\w+)\\\\s*\\\\(SKU'", "new": "r'(\\w+)\\s*\\(SKU'"}]})
assert r.get("test") == "passed" and "warning" not in r, r
assert (tb.tools["names"]["dir"] / "logic.py").read_text(encoding="utf-8") == good
# edits [] with a permission changes only the permission; edits [] alone is still an error
r = tb.forge({"name": "names", "edits": [], "permission": {"write": ["data/names.json"], "timeout": 180}})
assert r.get("test") == "passed" and tb.tools["names"]["perm"]["timeout"] == 180, r
assert (tb.tools["names"]["dir"] / "logic.py").read_text(encoding="utf-8") == good
assert "only the permission" in tb.forge({"name": "names", "edits": []})
print("patch mode checks passed")
