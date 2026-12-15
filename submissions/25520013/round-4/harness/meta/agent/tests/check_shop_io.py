"""Local fixture probe. No external calls, credentials, or writes outside the temp data directory."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

candidate = json.loads(Path(sys.argv[1]).read_bytes())["_toolsrc"]
modules = {}
for name, pair in candidate.items():
    module = {}
    exec(compile(pair["logic"], name, "exec"), module)
    modules[name] = module

with tempfile.TemporaryDirectory() as temp:
    os.chdir(temp)
    Path("data").mkdir()
    now = int(time.time())
    journal = Path("fixture.jsonl")
    rows = [{"ts": i, "tag": "한" * 90} for i in range(8000)]
    journal.write_bytes("\n".join(json.dumps(row, ensure_ascii=False) for row in rows).encode())
    real_open = open
    lengths = []
    class Tracked:
        def __init__(self, f):
            self.f = f
        def __enter__(self):
            return self
        def __exit__(self, *_):
            self.f.close()
        def seek(self, *args):
            return self.f.seek(*args)
        def read(self, size):
            data = self.f.read(size)
            lengths.append(len(data))
            return data

    def measured(*args, **kwargs):
        return Tracked(real_open(*args, **kwargs))

    for name in ("score", "policy", "demand_map", "regular_model", "forum_watch"):
        module = modules[name]
        with patch.dict(module, {"open": measured}):
            lengths.clear()
            assert [json.loads(line) for line in module["tail_lines"](journal, 600)] == rows[-600:], name
            assert sum(lengths) < journal.stat().st_size / 4, (name, lengths)
        print(name, "seek bytes", sum(lengths), "of", journal.stat().st_size)
    module = modules["restock"]
    with patch.dict(module, {"open": measured}):
        lengths.clear()
        assert module["recent_book"](journal, 7420) == rows[7420:]
        assert sum(lengths) < journal.stat().st_size / 4, lengths
    print("restock", "seek bytes", sum(lengths), "of", journal.stat().st_size)

    kit = SimpleNamespace(name="test")
    data = {}
    goods = [{"sku": f"SKU{i}", "unit": f"unit{i}", "cost": 1000, "grade": "A"} for i in range(100)]
    fixtures = {
        "market_trend": ("trend.json", {"old": {}, "events": [
            {"seq": i, "ts": now, "kind": "settle",
             "data": {"sku": f"SKU{i}", "grade": "A", "amount": 500}} for i in range(100)
        ], "catalog": {f"SKU{i}": {"kind": "food"} for i in range(100)}}),
        "price_rule": ("prices.json", {"now": now, "stock": {"units": goods}, "catalog": {}, "trend": {}}),
        "customer_book": ("regulars.json", {"old": {"hist": {
            f"buyer{i}": [[now, 1, "SKU1"]] for i in range(100)
        }}, "events": []}),
        "policy": ("policy_view.json", {"book": [], "policy": {"restock_cap": {g["sku"]: 3 for g in goods}},
                   "stock": {"units": goods}}),
    }
    for tool, (name, fixture) in fixtures.items():
        run = modules[tool]["run"]
        args = {"fixture": fixture}
        summary = run(args, kit)
        full = json.loads(Path("data", name).read_bytes())
        assert summary["file"] == f"data/{name}"
        limit = len(json.dumps({"ok": True, "result": summary}, ensure_ascii=False))
        assert limit < 1500, (tool, limit)
        assert len(json.dumps(full, ensure_ascii=False)) > limit
        if tool == "policy":
            assert full["policy"]["restock_cap"]["SKU99"] == 3
            assert run(dict(args, sku="SKU99"), kit)["view"][0]["sku"] == "SKU99"
        else:
            assert set(full) == set(run(dict(args, dry=True), kit))
        print(tool, "observation chars", limit, "full chars", len(json.dumps(full, ensure_ascii=False)))
