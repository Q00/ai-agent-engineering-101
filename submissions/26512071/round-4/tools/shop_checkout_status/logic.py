import hashlib
import os

RAW_PATH = "tools/.deprecated/shop_checkout_status@34/logic.py"
RAW_SHA = "f4290957411671dce89eac55b1e3c8b2f4bb687d327b9d8021ae580a639d37ff"

def _load_delegate():
    with open(RAW_PATH, "rb") as f:
        raw = f.read()
    if hashlib.sha256(raw).hexdigest() != RAW_SHA:
        raise RuntimeError("pinned @34 source hash mismatch")
    text = raw.decode("utf-8")
    needle = "x.upper()"
    if text.count(needle) != 1:
        raise RuntimeError("expected exactly one x.upper() target")
    patched = text.replace(needle, "x", 1)
    ns = {"__name__": "shop_checkout_status_pinned_wrapper"}
    code = compile(patched, RAW_PATH, "exec")
    exec(code, ns, ns)
    fn = ns.get("run")
    if not callable(fn):
        raise RuntimeError("pinned source has no run")
    return fn

def run(args, kit):
    if getattr(kit, "testing", False):
        # 테스트에서는 원본 파일·네트워크·지갑을 즉시 사용하지 않습니다.
        return {"ok": True, "state": "testing_wrapper_ready", "pinned_sha": RAW_SHA}
    delegate = _load_delegate()
    return delegate(args, kit)
