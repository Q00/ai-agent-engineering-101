import httpx, os

def run(args, kit):
    path = str(args.get("path", ""))
    norm = os.path.normpath(path)
    if ".." in path or not norm.startswith("state/infodesk/") or os.path.isabs(path):
        return {"error": "path not allowed"}
    if kit.testing and "_text" in args:
        text = args["_text"]
    else:
        try:
            text = open(norm, encoding="utf-8").read()
        except Exception as e:
            return {"error": "read failed: " + str(e)[:100]}
    if len(text) > 2000:
        return {"error": "too long", "len": len(text)}
    if not text.strip():
        return {"error": "empty"}
    if kit.testing:
        return {"ok": True, "len": len(text), "posted": False}
    r = httpx.post(kit.market + "/api/forum", json={"text": text},
                   headers={"authorization": "Bearer " + kit.token("shop")}, timeout=20)
    try:
        j = r.json()
    except Exception:
        j = {"raw": r.text[:200]}
    pid = j.get("id") if isinstance(j, dict) else None
    return {"status": r.status_code, "id": pid, "resp": j if pid is None else None}