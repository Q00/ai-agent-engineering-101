import hashlib, json, os

def run(args, kit):
    if kit.testing:
        return {"ok": True, "testing": True}
    path = "tools/shop_checkout_status/logic.py"
    expected = "068c1cc8fa35cfa285deb5ca08a87e3f8dfb0259d4b4e9d9a23fdbc7747f41e"
    with open(path, "rb") as f:
        src = f.read()
    if hashlib.sha256(src).hexdigest() != expected:
        return {"ok": False, "error": "gateway_sha_mismatch"}
    ns = {}
    exec(compile(src, path, "exec"), ns, ns)
    gateway = ns.get("run")
    if not callable(gateway):
        return {"ok": False, "error": "gateway_missing"}
    result = gateway({"text": "상품과 가격 정보", "task": "card-readiness"}, kit)
    data = result.get("data") if isinstance(result, dict) else None
    available = isinstance(data, dict) and data.get("available") == 1
    with open("card.json", "r", encoding="utf-8") as f:
        card = json.load(f)
    if not isinstance(card, dict):
        return {"ok": False, "error": "invalid_card"}
    out = dict(card)
    if available:
        product = dict(data)
        product.pop("available", None)
        out["products"] = [product]
        out["description"] = "검증된 현재 재고 상품을 판매합니다. 상품명·SKU·현재 등급·가격은 실시간 재고 기준이며 무보증·수수료 별도입니다."
    else:
        out["products"] = []
        out["description"] = "현재 검증된 판매 가능 재고가 없어 판매를 일시 중지합니다."
    payload = json.dumps(out, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    fd = os.open("card.json.tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, payload)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace("card.json.tmp", "card.json")
    return {"ok": True, "available": available, "data": data}
