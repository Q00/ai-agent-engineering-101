import hashlib, json, shutil, sys, time
from pathlib import Path
D, name, why = Path(sys.argv[1]), sys.argv[2], sys.argv[3]; T = D / "tools"
new, cur = T / f".hq-{name}", T / name
old_v = json.loads((cur / "forge.json").read_text())["version"]
p = new / "permission.yml"; s = p.read_text(encoding="utf-8")
import re
s = re.sub(r"(?m)^version: \d+", f"version: {old_v + 1}", s)
s = re.sub(r"(?m)^replaces: .*", f"replaces: {name}@{old_v}", s) if "replaces:" in s else s + f"replaces: {name}@{old_v}\n"
p.write_text(s, encoding="utf-8")
keep = T / ".deprecated" / f"{name}@{old_v}"
keep.parent.mkdir(exist_ok=True); shutil.rmtree(keep, ignore_errors=True)
shutil.move(str(cur), str(keep)); shutil.move(str(new), str(cur))
sha = lambda q: hashlib.sha256(q.read_bytes()).hexdigest()
rec = {"tool": name, "version": old_v + 1, "forged_at": int(time.time()), "kit": "v5.1", "by": "HQ: " + why,
       "sha256": {f: sha(cur / f) for f in ("permission.yml", "logic.py", "test.py")}}
(cur / "forge.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
with open(D / "logs" / "forge.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps({"ts": int(time.time()), "tool": name, "version": old_v + 1, "passed": True, "error": None, "by": ("" if why.startswith("lifeline") else "HQ install: ") + why}, ensure_ascii=False) + "\n")
print("installed", name, "v", old_v + 1)

# 11-27: a person's change goes into the change log too (hq/changes.jsonl, event human), so the consultant sees it
_now = int(time.time())
with open(D / "hq" / "changes.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps({"ts": _now, "at": time.strftime("%m-%d %H:%M", time.gmtime(_now + 9 * 3600)), "id": f"human-{_now}-{name}", "event": "human",
                        "source": "lifeline" if why.startswith("lifeline") else "diagnosis" if "diagnosis" in why else "owner", "kind": "tool", "what": f"{name} v{old_v + 1}: {why}"[:240], "ref": "logs/forge.jsonl"}, ensure_ascii=False) + "\n")
