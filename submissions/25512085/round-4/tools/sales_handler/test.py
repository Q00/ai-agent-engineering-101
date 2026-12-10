"""Unit tests for Pure Harness sales_handler."""
import contextlib
import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import logic


class DummyKit:
    market = "https://market.ourolabs.ai"
    name = "온종일마트"
    shop_url = "https://example.trycloudflare.com"
    waiting_manager = True

    def token(self, role):
        return "tok-test"

    def sign_jwt(self, payload, role):
        return "JWT:" + json.dumps(payload, sort_keys=True, ensure_ascii=False)


MOCK_INV = [
    {"sku": "Gab7c8b3d", "unit": "u-egg-c", "name": "한계란 난각1번 20구", "kind": "food", "grade": "C", "cost": 5000, "list_price": 9000, "hours_left": 14, "cert": "c1", "expired": False},
    {"sku": "Gab7c8b3d", "unit": "u-egg-a", "name": "한계란 난각1번 20구", "kind": "food", "grade": "A", "cost": 5500, "list_price": 9000, "hours_left": 83, "cert": "c2", "expired": False},
    {"sku": "G53c53244", "unit": "u-soy-1", "name": "맛있는 두유 GT 24팩", "kind": "food", "grade": "C", "cost": 4000, "list_price": 12000, "hours_left": 27, "cert": "c3", "expired": False},
    {"sku": "G59e3e5ff", "unit": "u-vac-1", "name": "[LG전자 직영] LG 싸이킹 POWER 청소기", "kind": "goods", "grade": "C", "cost": 61000, "list_price": 195010, "cert": "c4", "expired": False},
    {"sku": "Gdeadbeef", "unit": "u-nocert", "name": "인증서없는상품", "kind": "food", "grade": "A", "cost": 3000, "list_price": 6000, "hours_left": 50, "cert": None, "expired": False},
]


def test_inventory_snapshot_side_effect():
    cwd = os.getcwd()
    with contextlib.ExitStack() as stack:
        case = stack.enter_context(tempfile.TemporaryDirectory(prefix="sales-snapshot-fixture-"))
        os.chdir(case)
        stack.callback(os.chdir, cwd)
        target = Path(logic._SHOP_SNAPSHOT)
        target.parent.mkdir(parents=True)
        Path("logs").mkdir()
        now = int(time.time())
        inv = [
            dict(sku=f"G{i:08x}", unit=f"u{i}", name="테스트 실물", kind="food", grade="B",
                 cost=3000, list_price=10000, hours_left=95)
            for i in range(73)
        ]
        inv[1]["grade"] = None
        inv[2]["hours_left"] = 0.8
        payload = {"units": inv, "balance": 999999, "token": "fixture"}

        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return json.dumps(payload).encode()

        stack.enter_context(patch.object(logic.urllib.request, "urlopen", return_value=Response()))
        result = logic._fetch_inventory(DummyKit())
        assert result == inv
        doc = json.loads(target.read_bytes())
        assert set(doc) == {"observed_at", "total_skus", "total_units", "items"} and doc["total_units"] == 72
        assert all(set(x) == {"sku", "name", "count", "ABC", "min_h", "min_price"} for x in doc["items"])
        assert doc["items"][0]["ABC"] == "0/1/0" and doc["items"][1]["ABC"] is None


def test(run=None, kit=None):
    fn = run if callable(run) else logic.run
    test_inventory_snapshot_side_effect()
    cwd = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="pure-harness-") as td:
        os.chdir(td)
        orig_fetch = logic._fetch_inventory
        logic._fetch_inventory = lambda k: list(MOCK_INV)
        try:
            dk = DummyKit()
            prices = {u["unit"]: logic._compute_price(u, int(time.time()), {})[0] for u in MOCK_INV}

            # 1. Auto A2A customer inquiries (waiting_manager=False) defer cleanly to main ReAct loop
            dk.waiting_manager = False
            r_nl = fn({"text": "계란 20구랑 두부 있나요?", "claimed_from": "손님0", "task_id": "t-nl"}, dk)
            assert r_nl == {"defer": True} and not os.path.exists(logic.RESERVE_FILE), r_nl
            dk.waiting_manager = True

            # 1b. Manager text-only checkout call (even when kit.waiting_manager is False, agent_kit injects _waiting_text/_waiting_from)
            dk.waiting_manager = False
            r_mgr_txt = fn({
                "text": "한계란 난각1번 20구 C등급 1개 구매합니다. 서명된 결제서 발행해 주세요.",
                "task_id": "t-mgr-txt", "claimed_from": "엄승필-d1bd",
                "price": prices["u-egg-c"],
                "_waiting_text": "네, C등급 20구 한 판 진행할게요. 서명된 결제서 발행해 주세요.",
                "_waiting_from": "엄승필-d1bd",
            }, dk)
            assert r_mgr_txt.get("data") and r_mgr_txt["data"]["unit"] == "u-egg-c", r_mgr_txt
            dk.waiting_manager = True

            # 2. Explicit sku + grade checkout issues valid JWT + 120s reservation
            r_ok = fn({
                "sku": "Gab7c8b3d", "grade": "A", "quantity": 1, "task_id": "t-1",
                "price": prices["u-egg-a"],
                "_waiting_text": "난각1번 계란 A등급 20구 살게요. 결제서 주세요.",
                "_waiting_from": "손님1", "claimed_from": "손님1",
            }, dk)
            assert r_ok.get("data") and r_ok["data"]["unit"] == "u-egg-a" and r_ok["data"]["grade"] == "A", r_ok
            assert r_ok["data"]["checkout_jwt"].startswith("JWT:"), r_ok
            assert os.path.exists(logic.RESERVE_FILE)

            # 3. Same (buyer, task) same SKU/grade reissues the same held unit cleanly (timeout recovery)
            r_reissue = fn({
                "sku": "Gab7c8b3d", "grade": "A", "quantity": 1, "task_id": "t-1",
                "price": prices["u-egg-a"],
                "_waiting_text": "난각1번 계란 A등급 20구 살게요.", "_waiting_from": "손님1",
            }, dk)
            assert r_reissue["reuse_checkout"]["checkout_id"] == r_ok["checkout_id"], r_reissue

            # 3b. Same (buyer, task) different SKU is still blocked
            r_diff = fn({
                "sku": "G53c53244", "grade": "C", "quantity": 1, "task_id": "t-1",
                "price": prices["u-soy-1"],
                "_waiting_text": "두유 C등급 살게요.", "_waiting_from": "손님1",
            }, dk)
            assert r_diff.get("ok") is False, r_diff

            # 3c. Product name passed in sku field resolves via query fallback (reissue on same task t-1)
            r_name_sku = fn({
                "sku": "한계란 난각1번 20구", "grade": "A", "quantity": 1, "task_id": "t-1",
                "price": prices["u-egg-a"],
                "_waiting_text": "난각1번 계란 A등급 20구 결제서 주세요.", "_waiting_from": "손님1",
            }, dk)
            assert r_name_sku["reuse_checkout"]["checkout_id"] == r_ok["checkout_id"], r_name_sku

            # 4. Explicit item alias without claimed_from succeeds
            r_item = fn({
                "item": "G53c53244", "grade": "C", "quantity": 1, "task_id": "t-2",
                "price": prices["u-soy-1"],
                "_waiting_text": "두유 24팩 C등급 결제서 부탁해요.", "_waiting_from": "손님2",
            }, dk)
            assert r_item.get("data") and r_item["data"]["unit"] == "u-soy-1", r_item

            # 5. Customer refusal blocks checkout
            r_refuse = fn({
                "sku": "G59e3e5ff", "grade": "C", "quantity": 1, "task_id": "t-3",
                "price": prices["u-vac-1"],
                "_waiting_text": "청소기 가격만 알려주세요. 결제서 보내지 마세요.", "_waiting_from": "손님3",
            }, dk)
            assert r_refuse.get("ok") is False, r_refuse

            # 6. Explicit grade mismatch blocks checkout
            r_gm = fn({
                "sku": "Gab7c8b3d", "grade": "C", "quantity": 1, "task_id": "t-4",
                "price": prices["u-egg-c"],
                "_waiting_text": "계란 A등급만 살게요.", "_waiting_from": "손님4",
            }, dk)
            assert r_gm.get("ok") is False, r_gm

            # 7. Missing cert blocks checkout
            r_nc = fn({
                "sku": "Gdeadbeef", "grade": "A", "quantity": 1, "task_id": "t-5",
                "price": prices["u-nocert"],
                "_waiting_text": "인증서없는상품 A등급 살게요.", "_waiting_from": "손님5",
            }, dk)
            assert r_nc.get("ok") is False, r_nc

            # 8. Goods checkout sets private=True in signed JWT
            r_goods = fn({
                "sku": "G59e3e5ff", "grade": "C", "quantity": 1, "task_id": "t-6",
                "price": prices["u-vac-1"],
                "_waiting_text": "LG 청소기 C등급 살게요.", "_waiting_from": "손님6",
            }, dk)
            assert r_goods.get("data") and '"private": true' in r_goods["data"]["checkout_jwt"], r_goods
        finally:
            logic._fetch_inventory = orig_fetch
            os.chdir(cwd)


if __name__ == "__main__":
    test()
    print("PURE_HARNESS_TESTS_OK")
