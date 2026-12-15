"""Read-only R4 purchasing audit; never creates a quote or sends money."""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
from pathlib import Path
import runpy
import sqlite3
import sys
import time

import httpx


def inspect(root: Path) -> dict:
    root = root.resolve(strict=True)
    if Path.cwd().resolve() != root:
        raise ValueError("Run from the existing round-4 agent directory")
    sys.path.insert(0, str(root / "codex-r4"))
    spec = importlib.util.spec_from_file_location("procurement_audit_source", root / "codex-r4/procurement.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    card = httpx.get("http://127.0.0.1:18805/.well-known/agent-card.json", timeout=5, trust_env=False).json()
    if card.get("name") != "outseop-r4" or "shop" not in card.get("roles", []):
        raise ValueError("Unexpected existing shop card")

    class ReadOnlyKit:
        name = card["name"]
        market = module.sales.MARKET
        shop_url = card["supportedInterfaces"][0]["url"]

        def token(self, role):
            if role != "shop":
                raise ValueError("Unexpected identity")
            return (root / ".kit/worker-token").read_text().strip()

        def address(self, role):
            if role != "shop":
                raise ValueError("Unexpected wallet role")
            return card["wallets"]["shop"]

        def pay(self, *args, **kwargs):
            raise RuntimeError("Read-only audit cannot pay")

    market = module.Market(ReadOnlyKit())
    inventory, chain, catalog = market.snapshot(), market.chain(), market.catalog()
    now = time.time()
    database = root / "state/r4-benefits/benefits.sqlite3"
    db = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        finance = module.capacity(db, inventory, now, chain)
        goods = sum(unit["cost"] for unit in module.quality(inventory, now) if unit.get("kind") == "goods")
        dues = module.sales.whole(inventory.get("storage_due_with_next_lot"))
        forum = module.sales.whole(inventory.get("next_dislike_fee"))
        fixed = finance["cash_reserve"] - finance["holding_and_dues"]
        future6 = math.ceil(goods * inventory["storage_per_day"] * 6 / 24)
        reserve6 = fixed + dues + forum + future6
        equity_after_dues = max(0, finance["equity_at_cost"] - dues - forum - finance["pending_cost"])
        stock_room6 = equity_after_dues * 80 // 100 - finance["stock_cost"] - finance["pending_cost"]
        cash_room6 = finance["cash"] - reserve6 - finance["pending_cost"]
        policy_path = root / "host_inputs/stock-liquidity-policy.json"
        policy = json.loads(policy_path.read_text())
        native = runpy.run_path(str(root / "tools/stock_procurement/logic.py"))["load_previous"]()
        admission = native["profile"](root / "tools/stock_procurement", lambda: json.loads((root / "host_inputs/stock-liquidity-admission.json").read_text()))
        policy_active = native["operating_policy"](policy, now)
        summary = json.loads((root / "host_inputs/customer-demand-summary.json").read_text())
        summary_fresh = native["health"](summary, now, native["ancestors"](root / "tools/stock_procurement")[1]) is not None
        repeated = []
        prior = native["ancestors"](root / "tools/stock_procurement")[1]
        for term in summary.get("trial_terms", []):
            if term.get("request_events", 0) < 2:
                continue
            query_tokens = [prior["_words"](query) for query in term["queries"]]
            hits = []
            for sku, item in catalog.items():
                tokens = prior["_words"](item["name"]) | prior["_words"](item["category"])
                if any(query and query <= tokens for query in query_tokens):
                    hits.append({"sku": sku, "name": item["name"], "category": item["category"]})
            repeated.append({"canonical": term["canonical"], "request_events": term["request_events"],
                             "distinct_questions": term["distinct_questions"], "lexical_hits": hits,
                             "primary_use_fit": "not_established_by_lexical_search"})
        return {"schema": "r4-procurement-budget-audit.v1", "observed_at": now,
                "finance": finance, "reserve_components": {
                    "accrued_storage_due_next_lot": dues, "forum_dues": forum,
                    "future_storage_48h": finance["holding_and_dues"] - dues - forum,
                    "future_storage_6h": future6, "fixed_and_benefits": fixed,
                    "reserve_6h": reserve6, "cash_room_6h": cash_room6,
                    "stock_room_6h": stock_room6,
                    "spend_room_6h": max(0, min(100000, cash_room6, stock_room6)),
                    "shortfall_for_accrued_dues_alone": max(0, dues + forum - finance["cash"]),
                    "shortfall_for_6h_reserve": max(0, reserve6 + finance["pending_cost"] - finance["cash"])},
                "policy": {"admitted": admission, "active": policy_active is not None,
                           "policy_id": policy["policy_id"], "ends_at": policy["ends_at"],
                           "merchandise_limit": policy["merchandise_basket_limit_credits"],
                           "max_skus": policy["maximum_requested_skus"], "qty_per_new_sku": policy["new_sku_qty"]},
                "demand_summary_fresh": summary_fresh, "catalog_rows": len(catalog), "repeated_demand": repeated,
                "stock_intents": dict(db.execute("SELECT state,count(*) FROM stock_intent GROUP BY state").fetchall()),
                "quotes_created": 0, "payments_sent": 0}
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent-root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(inspect(args.agent_root), ensure_ascii=False, indent=2))
