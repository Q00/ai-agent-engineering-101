"""Check original publisher guards and fresh clearance candidates and copy."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
from unittest.mock import patch


OLD_TEST = Path("codex-r4/forum-marketing-15-test-frozen.py")
OLD_SHA = "5e41d24da474f50f571a6addb956bc70014e6f20ba77b630ec8950a316996d4b"


def test(run, kit):
    wire = run.__globals__
    old = wire["pinned_module"](wire["BASE"], wire["BASE_SHA"], "old_publisher")
    raw = OLD_TEST.read_bytes()
    assert sha256(raw).hexdigest() == OLD_SHA
    test_ns = {}
    exec(compile(raw, str(OLD_TEST), "exec"), test_ns)
    original = test_ns["test"](old.run, kit)
    wrapper = wire["load_owner"]().load_wrapper()
    impl = wrapper.optimize_classifier(wrapper.load_verified11())
    v9 = impl.load_owner().load_v9()
    parent = v9.PARENT
    now = 1796120000

    class Market:
        deadline = float("inf")
        shop_url = "https://synthetic.invalid/card"

        def __init__(self):
            self.posts = []

        def inventory(self):
            return [dict(unit="fixture-" + grade, sku="G1234500" + str(i), grade=grade, list_price=4500,
                         cost=1800, expires_at=None, cert={}, name="가상 재고", category="생활")
                    for i, grade in enumerate(("A", "B", "C"))]

        def chain(self):
            return 10**15, 100, 420, "0x" + "1" * 40

        def post(self, body):
            self.posts.append(body)
            return 200, len(self.posts) + 100

    with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.executescript(parent.SCHEMA)
        db.execute("CREATE TABLE sale (id TEXT, unit TEXT)")
        market = Market()
        fresh = parent.stock_offers(db, market, now)
        clearance = next(row for row in fresh if row["grade"] == "C")
        unit = market.inventory()[-1]
        old_terms, old_preferred = parent.shop._r4_clearance_original_pricing
        terms = old_terms(unit, 100, 420, 900)
        healthy = old_terms(unit, 100, 420)
        assert clearance["price"] == terms[1] < unit["cost"] < healthy[1]
        for offer in fresh:
            if offer["grade"] != "C":
                item = next(u for u in market.inventory() if u["sku"] == offer["sku"])
                assert offer["price"] == old_preferred(item, old_terms(item, 100, 420), 100, 420)
        advertised = dict(clearance, price=healthy[1])
        fingerprint = parent.offer_fingerprint(advertised, None)
        db.execute("INSERT INTO forum_publication(id,shop,round,sku,content,anchor,status,fingerprint,created,post) "
                   "VALUES(?,?,4,?,'fixture old offer',0,'posted',?,?,1)",
                   ("older", parent.shop.SHOP, advertised["sku"], fingerprint, now - 7200))
        rates = parent.DEFAULT_RATES
        token = impl.CURRENT.set({"market": market})
        try:
            assert not v9.spotlight_eligible(db, advertised, now, rates)
            candidates = v9.option_items(db, fresh, [], True, now, rates, True)
            assert any(item["sku"] == clearance["sku"] and item["price"] == terms[1]
                       and item["spotlight_eligible"] for item in candidates)
            with patch.object(parent, "available_options", return_value=([], fresh, [], True)), \
                 patch.object(v9, "active_policy", return_value=None):
                choice = {"action": "spotlight", "sku": clearance["sku"], "grade": "C"}
                accepted = parent.forum_publish(db, market, now, choice, rates)
                assert accepted["status"] == "posted" and len(market.posts) == 1
                text = market.posts[0]["text"]
                assert "첫 A2A 메시지" in text and "그 답변에서 결제권" in text
                assert f"{clearance['sku']} C등급" in text and f"{terms[1]:,} 크레딧" in text
                assert "먼저 문의해 주세요" not in text and "지금 구매할게요" not in text
                assert "재고비를 줄이기 위한 C등급 재고정리 특가입니다" in text and "낮은 마진" not in text
                assert "재고·가격만 확인하셔도 됩니다" in text and "시장 수수료·가스" in text
                assert parent.forum_publish(db, market, now + 1, choice, rates)["status"] == "cooldown"
                assert not v9.spotlight_eligible(db, clearance, now + 7200, rates)
                assert len(market.posts) == 1
        finally:
            impl.CURRENT.reset(token)
    return {"original": original, "verified_first_contact_guide": True,
            "new_clearance_fingerprint_visible_after_existing_cooldowns": True,
            "same_clearance_price_repeated_post_blocked": True, "non_clearance_price_unchanged": True,
            "mock_posts": 1, "network_posts": 0}
