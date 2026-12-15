import httpx

def run(args, kit):
    r = httpx.get(kit.market + "/api/inventory", headers={"authorization": "Bearer " + kit.token("shop")}, timeout=20)
    return {"status": r.status_code, "data": r.json()}
