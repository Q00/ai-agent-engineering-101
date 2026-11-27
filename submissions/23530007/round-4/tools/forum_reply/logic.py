import httpx, json
def run(args, kit):
    body = {"text": str(args.get("text",""))[:1900], "thread": int(args["post"])}
    if kit.testing:
        return {"testing": True, "body": body}
    r = httpx.post(kit.market + "/api/forum", json=body, headers={"authorization": "Bearer " + kit.token("shop")}, timeout=10)
    try:
        j = r.json()
    except Exception:
        j = r.text[:300]
    return {"status": r.status_code, "resp": str(j)[:600]}