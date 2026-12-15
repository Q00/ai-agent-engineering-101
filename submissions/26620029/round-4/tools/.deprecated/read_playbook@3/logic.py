import json, pathlib

def run(args, kit):
    name = args.get("file", "README.md")
    p = pathlib.Path("playbook") / pathlib.Path(name).name
    text = p.read_text(encoding="utf-8")
    if p.suffix == ".json" and args.get("key"):
        return json.loads(text).get(args["key"])
    start = int(args.get("start", 0))
    return {"file": p.name, "text": text[start:start + 6000], "more": len(text) > start + 6000}