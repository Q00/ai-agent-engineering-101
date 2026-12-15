"""Build inactive quote-only sources from the exact production Git blobs."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

STAGE = Path(__file__).resolve().parent
REPO = STAGE.parents[4]
PREFIX = STAGE.parents[1].relative_to(REPO).as_posix()
BASE = "df87e54500b6ec4529d67171e263562eeb8f42f1"  # c4f6732^
KIT = "kit/agent_kit.py"
LOGIC = "tools/sales_handler/logic.py"
TEST = "tools/sales_handler/test.py"
SOURCES = {
    KIT: "e1d1fa8935b983da1b9a83ecac54bb1154b6278e1a6e3127f415d61b2c4a38db",
    LOGIC: "819c0abe74debbda6067b048e9f9ef361e347c9dacf5672136f958ef11484280",
    TEST: "caaebb3c9cb330bf520054e26a388f11f7f75e06733b1b73675cce0d3b93f038",
}
PROTOCOL = 'QUOTE_PROTOCOL = "quote-only-v1"'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def git_bytes(path):
    return subprocess.check_output(["git", "show", f"{BASE}:{PREFIX}/{path}"], cwd=REPO)


def edit(text, *edits):
    for old, new in edits:
        if text.count(old) != 1:
            raise ValueError(f"expected exactly one baseline anchor: {old!r}")
        text = text.replace(old, new, 1)
    return text


def kit_changes(text):
    return edit(
        text,
        ('        cap = self.ctx["signer"].grant(name, perm, timeout)',
         f'''        sales_mode = (args or {{}}).get("mode", "issue") if name == "sales_handler" else None
        quote_only = sales_mode == "quote"
        quote_protocol = (name == "sales_handler"
                          and {PROTOCOL.encode()!r} in snap.as_bytes()["logic.py"].splitlines())
        if name == "sales_handler" and (manager_waiting is not None or quote_only):
            if not quote_protocol:
                return {{"ok": False, "error": "Installed sales tool does not support the quote-only protocol.",
                        "_handler": provenance}}
            if sales_mode not in ("quote", "issue") or (quote_only and manager_waiting is None):
                return {{"ok": False, "error": "Sales quotes require a waiting customer and a valid mode.",
                        "_handler": provenance}}
            price = (args or {{}}).get("price")
            if not quote_only and (type(price) is not int or price < 1):
                return {{"ok": False, "error": "No agreed price supplied. Quote the current price and ask for explicit confirmation; do not issue.",
                        "_handler": provenance}}
        # The paired auto A2A entrypoint only defers; it has no confirmed turn to sign.
        no_grant = quote_only or (quote_protocol and handler_kind == "a2a")
        cap = None if no_grant else self.ctx["signer"].grant(name, perm, timeout)'''),
        ('        if name == "sales_handler":\n            try:\n                sealed_cycle.record_checkout',
         '        if name == "sales_handler" and not quote_only:\n            try:\n                sealed_cycle.record_checkout'),
        ('            return {"ok": False, "error": _model_safe(result.get("error") or "Checkout not issued.")}',
         '''            failure = {"ok": False, "error": _model_safe(result.get("error") or "Checkout not issued.")}
            if result.get("reconfirm") is True and isinstance(result.get("quote"), dict):
                failure.update(reconfirm=True, quote=_model_safe(result["quote"]))
            return failure'''),
        ('''                         "Use shop_inventory for information only. Only for a confirmed purchase, call sales_handler "
                         "with the waiting task_id, sku, grade, quantity and agreed price. If no checkout_ref is "
                         "returned, do not claim issuance or promise later delivery."''',
         '''                         "For a price inquiry, call sales_handler with mode='quote', the waiting task_id, sku, grade and quantity=1. "
                         "Skip shop_inventory only when the customer or trusted conversation history already identifies the SKU. "
                         "Otherwise look up the SKU with shop_inventory; if it or the grade is ambiguous, ask, never guess. "
                         "Reply with the quoted SKU, grade and exact price explicitly in customer-visible text (for example: "
                         "SKU G1234abcd / B등급 / 1개 / 3248원); that text is carried into the next turn's history. "
                         "Use input_required, no checkout or attachment. For a price-only request, give the quote only. "
                         "For a purchase, issue only after explicit acceptance of the immediately preceding quote in this conversation; "
                         "use mode='issue' and that exact SKU, grade, quantity and price, with the current waiting task_id. "
                         "If acceptance, SKU, grade or agreed price is missing or ambiguous, do not issue: quote first or clarify. "
                         "If the tool returns reconfirm=true or the price changed, put the new SKU, grade and price in reply text and ask for explicit reconfirmation "
                         "in the next turn; never retry issuance in this turn. If no checkout_ref is returned, "
                         "do not claim issuance or promise later delivery."'''),
    )


def logic_changes(text):
    return edit(
        text,
        ("RESERVE_TTL = 120", f"RESERVE_TTL = 120\n{PROTOCOL}"),
        (r"가격만\s*알려",
         r"(?:가격|견적)\s*만(?=\s*(?:[.!?,]|$|요(?:[.!?]|\s|$)|알려|안내|확인|보고|부탁|주세요|보내))"),
        ('''def _price_matches(unit: dict, now_ts: int, policy: dict, target: int) -> bool:
    return target in (_compute_price(unit, now_ts, policy, 1)[0], _compute_price(unit, now_ts, policy, 0)[0])


''', ""),
        ("def _fetch_inventory(kit) -> list:", "def _fetch_inventory(kit, *, snapshot=True) -> list:"),
        ("    if isinstance(raw, list):\n        _snapshot_sales_inventory",
         "    if snapshot and isinstance(raw, list):\n        _snapshot_sales_inventory"),
        ("    sku, query, grade, ask, err = _parse_checkout_args(args)",
         '''    mode = args.get("mode", "issue")
    if mode not in ("issue", "quote"):
        return _fail("지원하지 않는 판매 도구 모드입니다.")
    quote_only = mode == "quote"
    if quote_only and args.get("reissue"):
        return _fail("가격 조회와 재발급은 동시에 요청할 수 없습니다.")
    parsed = {k: v for k, v in args.items() if k != "price"} if quote_only else args
    sku, query, grade, ask, err = _parse_checkout_args(parsed)'''),
        ("    if _REFUSE_CHECKOUT_RE.search(text):", "    if not quote_only and _REFUSE_CHECKOUT_RE.search(text):"),
        ("        units = _fetch_inventory(kit)", "        units = _fetch_inventory(kit, snapshot=False) if quote_only else _fetch_inventory(kit)"),
        ('''    for u in candidates:
        p, note = _compute_price(u, now_ts, policy)
        if ask is not None and not _price_matches(u, now_ts, policy, ask):
            continue
        chosen, price, price_note = u, p, note
        break

    if chosen is None:
        return _fail("요청하신 가격 조건과 현재 판매가가 일치하는 실물이 없습니다.")
''',
         '''    current_quote = None
    for u in candidates:
        p, note = _compute_price(u, now_ts, policy)
        if current_quote is None:
            current_quote = {"sku": sku, "grade": grade, "quantity": 1, "price": p}
        if quote_only:
            return {"ok": True, "quote": current_quote}
        # Never accept an alternate/non-discounted price and then sign a different price.
        if ask is not None and ask != p:
            continue
        chosen, price, price_note = u, p, note
        break

    if chosen is None:
        return {**_fail("합의한 가격과 현재 판매가가 다릅니다. 새 견적을 확인하고 다시 수락해 주세요."),
                "reconfirm": True, "quote": current_quote}
'''),
    )


def test_changes(text):
    return edit(
        text,
        ("logic._fetch_inventory = lambda k: list(MOCK_INV)", "logic._fetch_inventory = lambda k, **kw: list(MOCK_INV)"),
        ('''            # 6. Explicit grade mismatch blocks checkout''',
         '''            quote_args = {
                "sku": "G59e3e5ff", "grade": "C", "quantity": 1, "task_id": "t-quote",
                "_waiting_text": "청소기 C등급 가격만요. 결제서 보내지 마세요.", "_waiting_from": "손님3",
            }
            with (patch.object(logic, "_write_json_atomic") as write,
                  patch.object(logic, "_audit_checkout") as audit, patch.object(dk, "sign_jwt") as sign):
                q = fn(dict(quote_args, mode="quote"), dk)
                assert q.get("ok") is True and q["quote"]["price"] > 0 and "data" not in q, q
                for refusal in ("가격만", "청소기 C등급 가격만요.", "가격만 알려 주세요.",
                                "견적만 부탁합니다.", "결제서 보내지 마세요."):
                    request = dict(quote_args, _waiting_text=refusal, price=q["quote"]["price"])
                    refused = fn(request, dk)
                    assert refused.get("error") == "손님 발급 거절", refused
                    assert fn(dict(request, mode="quote"), dk) == q
                agreed = dict(quote_args, _waiting_text="청소기 C등급 구매합니다.")
                mismatch = fn(dict(agreed, price=q["quote"]["price"] + 1), dk)
                assert mismatch.get("reconfirm") is True and mismatch["quote"] == q["quote"], mismatch
                assert not write.called and not audit.called and not sign.called
            exact = fn(dict(agreed, price=q["quote"]["price"]), dk)
            assert exact["data"]["price"] == q["quote"]["price"], exact

            # 6. Explicit grade mismatch blocks checkout'''),
        # The exact-price test above reserves the sole goods unit; the old goods assertion
        # should exercise the same-task retry, not an unrelated competing reservation.
        ('"task_id": "t-6",\n                "_waiting_text": "LG 청소기 C등급 살게요.", "_waiting_from": "손님6",',
         '"task_id": "t-quote",\n                "_waiting_text": "LG 청소기 C등급 살게요.", "_waiting_from": "손님3",'),
    )


def build(output):
    output = output.resolve()
    if not output.is_relative_to(STAGE) or output == STAGE:
        raise ValueError("output must be a new directory under quote_only_release")
    files = {}
    for path, change in ((KIT, kit_changes), (LOGIC, logic_changes), (TEST, test_changes)):
        raw = git_bytes(path)
        if digest(raw) != SOURCES[path]:
            raise ValueError(f"baseline SHA-256 mismatch: {path}")
        files[path] = change(raw.decode("utf-8")).encode("utf-8")
        compile(files[path], path, "exec")
    output.mkdir()
    for path, raw in files.items():
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    report = {"base_commit": BASE, "source_sha256": SOURCES,
              "candidate_sha256": {path: digest(raw) for path, raw in files.items()}}
    (output / "manifest.json").write_bytes((json.dumps(report, indent=2, sort_keys=True) + "\n").encode("ascii"))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory below this staging folder")
    print(json.dumps(build(parser.parse_args().output), ensure_ascii=False, indent=2))
