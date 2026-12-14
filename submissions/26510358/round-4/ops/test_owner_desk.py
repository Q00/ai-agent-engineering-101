"""python ops/test_owner_desk.py : the owner desk's parsing, stuck clock, alerts and limit bounds, on a temp dir."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import owner_desk as d  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="owner-desk-"))
d.R, d.STATE, d.LEDGER = tmp, tmp / ".kit" / "desk_state.json", tmp / ".kit" / "desk_ledger.json"
(tmp / "logs").mkdir()
NOTES = """NOW
FUNNEL 2026-11-26 14:30 m=81 i=0 c=0 s=0 today=0
EXP 2026-11-26 13:00 stage=i diff=card nouns change=short nouns card judge=14:00 result=81/0/0/0 reverted
EXP 2026-11-26 14:20 stage=i diff=price gap change=eggs to median judge=15:20 result=
WIN yms979|계란 20구 · 취나물 · 총각김치|350|30|-5%
WIN 우리|계란 B 특란 20구 신선|43|13|+14%
LOSS 2026-11-26 14:10 egg-b 12000
LOSS 2026-11-26 14:12 tea-b 13000
LOSS 2026-11-25 09:00 old 99999
"""
day0 = 1795671000.0                                          # 2026-11-26 local, any fixed time
(tmp / "owner_vetoes.jsonl").write_text(json.dumps({"exp": "2026-11-26 14:20", "action": "stop"}) + "\n")

a = d.dash(now=day0, notes=NOTES)
f = a["funnel"]
assert (f["m"], f["i"], f["blocked"]) == (81, 0, "i"), f
assert [e["state"] for e in a["experiments"]] == ["reverted", "open"], a["experiments"]
assert a["experiments"][1]["change"] == "eggs to median" and a["experiments"][1]["veto"] == "stop"
assert a["winners"][1] == {"shop": "우리", "card": "계란 B 특란 20구 신선", "units": "43", "lines": "13", "gap": "+14%"}
import time  # noqa: E402
if time.strftime("%F", time.localtime(day0)) == "2026-11-26":   # LOSS dates are local; skip off-timezone hosts
    assert a["loss_today"] == 25000 and any(x["kind"] == "loss" for x in a["alerts"]), a
assert not any(x["kind"] == "stuck" for x in a["alerts"])        # just started
b = d.dash(now=day0 + 2 * 3600 + 1, notes=NOTES)                  # same stage two hours later
assert any(x["kind"] == "stuck" for x in b["alerts"]), b["alerts"]
c = d.dash(now=day0 + 3 * 3600, notes=NOTES.replace("i=0 c=0", "i=3 c=0"))   # moved on: clock restarts
assert c["funnel"]["blocked"] == "c" and not any(x["kind"] == "stuck" for x in c["alerts"])
assert c["tokens"]["per_settle"] is None                          # no settle today: no ratio

v = d.clean_limits({"max_loss_per_day": "40000", "daily_tokens": 8000000, "note": " x "})
assert v["max_loss_per_day"] == 40000 and v["daily_tokens"] == 8000000 and v["note"] == "x"
for bad in ({"max_pay_per_call": -1}, {"daily_tokens": 10**9}, {"max_pay_per_day": "lots"}):
    try:
        d.clean_limits(bad)
        raise AssertionError(f"accepted {bad}")
    except ValueError:
        pass
(tmp / "app-data").mkdir()
(tmp / "app-data" / "owner_limits.json").write_text(json.dumps({"at": 100, "max_loss_per_day": 41000, "note": "p"}))
d.apply_app_limits()
o = json.loads((tmp / "owner_limits.json").read_text())
assert (o["max_loss_per_day"], o["note"], o["req_at"]) == (41000, "p", 100) and d.limits()["req_at"] == 100, o
(tmp / "owner_limits.json").write_text(json.dumps(dict(o, note="ios")))       # an iOS save after it: not undone
d.apply_app_limits()
assert json.loads((tmp / "owner_limits.json").read_text())["note"] == "ios"
(tmp / "app-data" / "owner_limits.json").write_text(json.dumps({"at": 101, "max_pay_per_call": -5}))
d.apply_app_limits()
assert d._app["limits_error"]["at"] == 101 and json.loads((tmp / "owner_limits.json").read_text())["note"] == "ios"
(tmp / "app-data" / "owner_limits.json").write_text("{broken")
d.apply_app_limits()                                                          # broken file: nothing happens
(tmp / "app-data" / "owner_limits.json").unlink(); (tmp / "owner_limits.json").unlink(); d._app["limits_error"] = None
print("app limits ok")
assert d.parse_funnel("REVIEW 2026-11-26 13:55 credits=1 funnel=153/1/0/0 share=0")["i"] == 1
# LEARNED, WANTED, market (rank history, forum posts per shop)
d.RANKS = tmp / ".kit" / "desk_rank.json"
n2 = NOTES.replace("NOW", "RULES\nLEARNED 2026-11-26 포럼 목록 글 -> 5분 안 문의 3~4건\nNOW") + "WANTED 현미 2kg, 냉장고\n"
e = d.dash(now=day0, notes=n2)
assert e["learned"] == ["2026-11-26 포럼 목록 글 -> 5분 안 문의 3~4건"], e["learned"]
assert e["wanted"] == {"source": "notes.md", "items": [{"item": "현미 2kg, 냉장고", "n": None}]}, e["wanted"]
(tmp / "wanted.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in [
    {"ts": day0 - 60, "item": "현미 2kg"}, {"ts": day0 - 120, "item": "현미 2kg"}, {"ts": day0 - 90000, "item": "old"},
    {"ts": day0 - 30, "item": "냉장고"}]) + "\nnot json\n")
assert d.dash(now=day0, notes=n2)["wanted"]["items"] == [{"item": "현미 2kg", "n": 2}, {"item": "냉장고", "n": 1}]
board = {"shops": [{"name": "yms979", "rank": 3}, {"name": "Hermes Shop", "rank": 11}, {"name": "gone", "rank": None}]}
forum = [{"ts": day0 - 60, "author": "yms979"}, {"ts": day0 - 120, "author": "yms979"},
         {"ts": day0 - 30, "author": "Hermes Shop"}, {"ts": day0 - 7200, "author": "Hermes Shop"}]
m = d.refresh_market(now=day0, board=board, forum=forum)
assert (m["rank"], m["of"]) == (11, 2) and m["forum"] == {"ours": 1, "top": [{"shop": "yms979", "n": 2}, {"shop": "Hermes Shop", "n": 1}]}, m
board["shops"][1]["rank"] = 9
assert [r for _, r in d.refresh_market(now=day0 + 60, board=board, forum=[])["history"]] == [11, 9]
assert d.refresh_market(now=day0 + 120, board=board, forum=[])["history"][-1][1] == 9   # unchanged rank: no new point
assert d.dash(now=day0, notes=n2)["market"]["rank"] == 9
print("owner_desk ok")

# harness: health rows, a memory change is logged between two snapshots, forge rows join the timeline
(tmp / "notes.md").write_text("RULES\nA\n", encoding="utf-8")
(tmp / "logs" / "react.jsonl").write_text(json.dumps({"ts": day0, "action": "sleep", "args": {"seconds": 600}}) + "\n")
(tmp / "logs" / "forge.jsonl").write_text(json.dumps({"ts": day0, "tool": "recall", "version": 2, "passed": False, "error": "x"}) + "\n")
d.track_changes(day0)
(tmp / "notes.md").write_text("RULES\nB\n", encoding="utf-8")
d.track_changes(day0 + 60)
h = d.harness(now=day0 + 120)
assert h["health"][0]["key"] == "loop" and h["health"][0]["state"] == "ok", h["health"][0]
assert next(r for r in h["health"] if r["key"] == "tools")["state"] == "warn"                          # the last forge failed its test
mem = [c for c in h["changes"] if c["kind"] == "memory"]
assert mem and mem[0]["added"] == ["B"] and mem[0]["removed"] == ["A"], h["changes"]
assert any(c["kind"] == "tool" and c["title"] == "recall v2" for c in h["changes"])
print("harness ok")

t = d.count_talks([{"ts": day0, "to": "Hermes Shop", "from_role": "buyer"}, {"ts": day0, "to": "골목상회", "from_role": "buyer"},
                   {"ts": day0, "to": "골목상회", "from_role": "buyer"}, {"ts": day0, "to": "x", "from_role": "shop"},
                   {"ts": day0 - 7200, "to": "Hermes Shop", "from_role": "buyer"}], day0 + 60)
assert t["ours"] == 1 and t["top"][0] == {"shop": "골목상회", "n": 2} and t["shops"] == 2, t
print("talks ok")

(tmp / ".kit").mkdir(exist_ok=True)                             # what pages saved before kit v5.3, read only now
(tmp / ".kit" / "chatlog.jsonl").write_text("\n".join(json.dumps(m) for m in [
    {"who": "owner-1", "text": "hi", "ts": 1}, {"who": "card", "id": "ab", "title": "T", "text": "x", "ts": 2},
    {"who": "owner-1", "text": "hi", "ts": 1.4}, {"who": "agent", "text": "yo", "ts": 3},
    {"who": "card", "id": "pg1", "title": "REVIEW 10:00", "text": "b", "ts": day0 + 8}]) + "\n")
assert [m["who"] for m in d.chatlog()][:3] == ["owner-1", "card", "agent"]
assert not hasattr(d, "chatlog_add")
print("chatlog ok")

(tmp / "logs" / "app.jsonl").write_text(json.dumps({"ts": day0 + 5, "said_first": "첫 정산!", "page_open": False}) + "\n")
with open(tmp / "logs" / "react.jsonl", "a") as fh:
    fh.write(json.dumps({"ts": day0 + 9, "action": "app_show_card", "args": {"title": "REVIEW 10:00", "body": "b"}}) + "\n")
cl = d.chatlog()
assert sum(1 for m in cl if m.get("title") == "REVIEW 10:00") == 1 and any(m.get("text") == "첫 정산!" for m in cl), cl
a = d.activity(now=day0 + 60, notes=NOTES)
kinds = {e["kind"] for e in a["events"]}
assert {"say", "card", "exp", "tool"} <= kinds, kinds
print("activity ok")

h = [[i, i % 30 + 1] for i in range(1000)]
th = d.thin(h, 400)
assert len(th) <= 401 and th[0] == h[0] and th[-1] == h[-1], len(th)
assert d.thin(h[:10], 400) == h[:10]
print("thin ok")

(tmp / "customers.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in [
    {"at": day0 - 90000, "claimed_from": "a", "task_id": "t1", "text": "계란", "reply": "있어요", "response_data": {"checkouts": [1]}},
    {"at": day0 - 60, "claimed_from": "a", "task_id": "t2", "text": "쌀", "reply": "없음"},
    {"at": day0 - 30, "claimed_from": "a", "task_id": "t2", "text": "쌀 말고", "reply": "없음"},
    {"at": day0 - 10, "claimed_from": "b", "task_id": "t3", "text": "두부", "reply": "x"}]) + "\n")
cu = d.customers(now=day0)
assert {k: cu["summary"][k] for k in ("customers", "returning", "multi_day", "bought", "repeats", "today")} == \
    {"customers": 2, "returning": 1, "multi_day": 1, "bought": 1, "repeats": 1, "today": 2}, cu["summary"]
assert cu["list"][0]["affinity"] is None and "tiers" not in cu["summary"] and cu["summary"]["daily"] == []   # no profiles file
assert cu["list"][0]["who"] == "b" and cu["list"][1]["convs"] == 2
assert len(d.customers(who="a")["messages"]) == 3 and d.customers(who="zz")["messages"] == []
(tmp / "buyer_profiles.json").write_text("{broken")                    # broken file: same answer as none
assert d.customers(now=day0)["list"][0]["tier"] is None
(tmp / "buyer_profiles.json").write_text(json.dumps({"at": "2026-11-26 14:00", "tiers": {"regular": 1, "new": 1}, "affinity_avg": 0.1,
    "open_issues": 1, "buyers": {"a": {"affinity": 0.42, "tier": "regular", "open_issue": "쌀 품절 안내 약속", "card": "쌀을 찾는 단골",
                                       "claims": [{"since": "11-26", "text": "쌀 입고 알림", "status": "open"}],
                                       "mood": {"word": "답답함", "until": "2026-11-26 18:00"}},
                                 "b": {"affinity": -3, "tier": "at_risk"}}}, ensure_ascii=False))
(tmp / "ops").mkdir(exist_ok=True)
(tmp / "ops" / "customer_memory_daily.jsonl").write_text("".join(json.dumps({"day": f"11-{i:02d}", "affinity_avg": i / 100}) + "\n" for i in range(1, 21)))
cu = d.customers(now=day0)
ra, rb = {r["who"]: r for r in cu["list"]}["a"], {r["who"]: r for r in cu["list"]}["b"]
assert (ra["affinity"], ra["tier"], ra["open_issue"]) == (0.42, "regular", "쌀 품절 안내 약속") and ra["mood"]["word"] == "답답함", ra
assert (rb["affinity"], rb["tier"], rb["open_issue"]) == (-1.0, "at_risk", None), rb          # clamped to -1..+1
s_ = cu["summary"]
assert s_["tiers"] == {"regular": 1, "new": 1} and s_["affinity_avg"] == 0.1 and s_["open_issues"] == 1
assert len(s_["daily"]) == 14 and s_["daily"][-1]["day"] == "11-20"
wa = d.customers(who="a")
assert wa["card"] == "쌀을 찾는 단골" and wa["claims"][0]["status"] == "open" and len(wa["messages"]) == 3
assert d.customers(who="zz")["claims"] == []
print("customers ok")

# 12-01: experiment baseline from the funnel history, trace window, next wake, pause flag, shim gate
e2 = d.dash(now=day0, notes=NOTES)["experiments"]
assert "baseline" not in e2[1], e2[1]                       # the only funnel seen (14:30) is after the 14:20 start
assert e2[0]["outcome"] == "81/0/0/0" and e2[0]["evidence"][0].startswith("EXP 2026-11-26 13:00")
e3 = d.parse_experiments(NOTES + "EXP 2026-11-26 15:00 stage=i diff=x change=y judge=16:00 result=90/2/1/0 kept\n", {})
assert e3[-1]["baseline"] == "81/0/0/0" and e3[-1]["outcome"] == "90/2/1/0", e3[-1]
e4 = d.parse_experiments("EXP 2026-11-26 15:00 stage=i diff=x change=y judge=16:00 result=9/2/1/0 kept (이전 5/1/0/0)\n", {})
assert e4[0]["baseline"] == "5/1/0/0" and e4[0]["baseline_src"] == "에이전트가 적은 이전 값", e4[0]
rows = [{"ts": day0 - 300, "action": "market_call", "thought": "a", "args": {"secret": 1}},
        {"ts": day0 - 100, "action": "reply", "thought": "b"}, {"ts": day0 + 50, "action": "sleep", "args": {"seconds": 600}}]
(tmp / "logs" / "react.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
tr = d.trace(day0 - 400, day0)
assert [s["action"] for s in tr["steps"]] == ["market_call", "reply"] and "args" not in tr["steps"][0], tr
assert d.next_wake(day0 + 60) == int(day0 + 650) and d.next_wake(day0 + 700) is None
assert d.ANY_FUNNEL.search("FUNNEL 2026-11-26 14:47 KST 1h market≈58/inquiries=0/checkouts=0/settles=0; x").groups()[5:] == ("58", "0", "0", "0")
print("pass 2 ok")

pm = d.permission_of("name: pay_guard\ndescription: 송금\npermission:\n  network: [market.ourolabs.ai]\n  write: [pay_log.json, tmp/test/]\n  wallet: [pay]\n  pay_limit: 472180\nversion: 17\n")
assert pm["wallet"] == ["pay"] and pm["pay_limit"] == "472180" and pm["write"] == ["pay_log.json", "tmp/test/"], pm
(tmp / "tools" / "pay_guard").mkdir(parents=True)
(tmp / "tools" / "pay_guard" / "permission.yml").write_text("description: 송금\npermission:\n  write: [tmp/test/]\n  wallet: [pay]\nversion: 2\n")
(tmp / "logs" / "forge.jsonl").write_text(json.dumps({"ts": day0, "tool": "pay_guard", "version": 2, "passed": False, "error": "x"}) + "\n")
tg = d.tools_registry(day0)["tools"][0]
assert (tg["access"], tg["state"], tg["versions"][0]["version"]) == ("pay", "check", 2), tg
print("tools ok")

# the access cookie read as the kit's gate reads it: every Cookie header (HTTP/2 browsers like Aside send several)
import http.client  # noqa: E402
import io  # noqa: E402
(tmp / ".kit").mkdir(exist_ok=True)
(tmp / ".kit" / "app.key").write_text("good-key\n")
def allowed(raw):
    h = d.Handler.__new__(d.Handler)
    h.headers = http.client.parse_headers(io.BytesIO(raw.encode() + b"\r\n"))
    return h.allowed()
assert allowed("Cookie: miniapp_access=good-key\r\n")
assert allowed("Cookie: _x=1\r\nCookie: miniapp_access=good-key\r\n")              # split across headers
assert allowed('Cookie: a=b; miniapp_access="good-key"\r\n')                         # quoted
assert not allowed("Cookie: miniapp_access=bad\r\n") and not allowed("Cookie: x=1\r\n") and not allowed("")
print("cookie ok")

# income statement from our ledger rows: settles by shop URL (from our join), cost of each sold unit from its supply row
pages = [[{"seq": 1, "ts": day0 - 90000, "kind": "join", "data": {"name": d.SHOP_NAME, "url": "https://s.example"}},
          {"seq": 2, "ts": day0 - 90000, "kind": "grant", "data": {"shop": d.SHOP_NAME, "credits": 5000}},
          {"seq": 3, "ts": day0 - 80000, "kind": "supply", "data": {"shop": d.SHOP_NAME, "qty": 2, "total": 600, "units": ["u1", "u2"],
                                                                     "storage": 5, "fees": 5, "sku": "A"}},
          {"seq": 4, "ts": day0 - 80000, "kind": "supply", "data": {"shop": "other", "qty": 1, "total": 999, "units": ["x"]}}],
         [{"seq": 5, "ts": day0, "kind": "settle", "data": {"shop": "https://s.example", "amount": 500, "unit": "u1", "sku": "A", "name": "사과"}},
          {"seq": 6, "ts": day0, "kind": "settle", "data": {"shop": "https://other", "amount": 900, "unit": "x"}},
          {"seq": 7, "ts": day0, "kind": "expire", "data": {"shop": d.SHOP_NAME, "units": ["u2"], "cost": 300}},
          {"seq": 8, "ts": day0, "kind": "broken", "data": {"shop": "https://s.example", "refunded": 50, "unit": "u1"}}], []]
calls = []
def fake(path):
    calls.append(path)
    return pages[len(calls) - 1] if len(calls) <= len(pages) else []
d.sync_ledger(pages=1, fetch=fake)
st = d.sync_ledger(fetch=fake)                                       # resumes from the cursor
assert calls[:2] == ["/api/ledger?after=0", "/api/ledger?after=4"] and st["seq"] == 8 and len(st["rows"]) == 5, (calls, st)
pl = d.pnl(0, now=day0)
t = pl["total"]
assert (t["revenue"], t["cogs"], t["gross"], t["expire"], t["fees"], t["refunds"], t["operating"]) == (500, 300, 200, 300, 10, 50, -160), t
assert pl["stock_value"] == 0 and pl["start_credits"] == 5000 and pl["items"][0]["profit"] == 200, pl
assert d.pnl(1, now=day0)["total"]["fees"] == 0                     # the supply was the day before
p1 = d.pnl(1, now=day0)
assert p1["prev"]["fees"] == 10 and p1["waste"][0]["cost"] == 300 and p1["waste_rows"][0]["skus"][0]["sku"] == "?", p1
pd = d.pnl(day=time.strftime("%F", time.localtime(day0 - 80000)), now=day0)
assert pd["total"]["fees"] == 10 and pd["total"]["revenue"] == 0 and pd["until"] - pd["since"] == 86400, pd
d.sync_ledger(fetch=lambda p: (_ for _ in ()).throw(OSError("down")))
assert "down" in d._led["error"] and len(json.loads(d.LEDGER.read_text())["rows"]) == 5
print("pnl ok")

# 12-10: MeshKit Preference Memory, ACP Mesh state/execution, Trust Paths, and Shop Analytics
pr0 = d.preferences()
assert pr0["items"] == [] and pr0["schemaVersion"] == "meshkit-preference-memory/v1", pr0
saved = d.save_preference({"key": "payment_proof_policy", "value": "온체인 영수증 검증 후 정산", "category": "trust", "importance": 0.9})
assert saved["key"] == "payment_proof_policy" and saved["status"] == "promoted", saved
d.save_preference({"key": "margin_floor", "value": "신선식품 원가 아래 처분 금지", "category": "pricing", "importance": 0.8})
assert len(d.preferences()["items"]) == 2
assert [x["key"] for x in d.preferences(query="영수증")["items"]] == ["payment_proof_policy"]
try:
    d.save_preference({"key": "bad key!", "value": "x"})
    raise AssertionError("accepted invalid preference key")
except ValueError:
    pass
try:
    d.save_preference({"key": "echo_test", "value": "   "})
    raise AssertionError("accepted blank preference value")
except ValueError:
    pass
assert d.delete_preference("margin_floor")["deleted"] is True
assert len(d.preferences()["items"]) == 1
print("preferences ok")

ms = d.mesh_state(now=day0)
assert ms["schemaVersion"] == "meshkit-acp-superapp/v1"
assert any(a["appId"] == "app.hermes-shop" for a in ms["apps"]), ms["apps"]
ex_off = d.mesh_execute({"capabilityId": "shop.catalog_quote", "arguments": {"query": "사과"}}, now=day0)
assert ex_off["route"] == "offchain_app_call" and ex_off["status"] == "succeeded" and ex_off["receiptId"], ex_off
try:
    d.mesh_execute({"capabilityId": "shop.reserve_order", "arguments": {"item": "사과", "budget_krw": "5000"}, "approved": False}, now=day0)
    raise AssertionError("allowed spend:money without consent")
except ValueError:
    pass
ex_on = d.mesh_execute({"capabilityId": "shop.reserve_order", "arguments": {"item": "사과", "budget_krw": "5000"}, "approved": True}, now=day0)
assert ex_on["route"] == "onchain_payment" and ex_on["status"] == "succeeded" and ex_on["orderId"].startswith("HRM-"), ex_on
ms2 = d.mesh_state(now=day0)
assert len(ms2["executions"]) == 2 and ms2["executions"][0]["capabilityId"] == "shop.reserve_order", ms2["executions"]
print("mesh ok")

# Trust paths (graph nodes/edges + cashflow bridge)
d._chain["value"] = {
    "at": int(day0), "checked": 1, "verified": 1, "failed": [], "error": "",
    "wallet": "0xabc", "balance": 5100, "ledger": 5100,
    "sales": [{"ts": int(day0), "sku": "A", "name": "사과", "grade": "A", "amount": 500,
               "tx_hash": "0x" + "1" * 64, "tx_url": "https://explorer-testnet.maroo.io/tx/0x" + "1" * 64, "verified": True}],
}
d._chain["at"] = day0
tp = d.trust_paths(now=day0)
assert tp["network"] == "maroo-testnet" and len(tp["records"]) == 1, tp
rec0 = tp["records"][0]
assert rec0["receiptStatus"] == "verified" and len(rec0["graphNodes"]) == 4 and len(rec0["graphEdges"]) == 3, rec0
assert tp["cashflow"]["revenue_in"] == 500 and tp["cashflow"]["supply_out"] == 600 and tp["cashflow"]["waste_out"] == 300, tp["cashflow"]
print("trust_paths ok")

# Analytics (overview, 24h hourly, funnel, sku_efficiency, customer_health, agent_roi)
(tmp / "logs" / "llm-shim.jsonl").write_text(json.dumps({
    "ts": day0, "status": 200, "usage": {"total_tokens": 120000}
}) + "\n", encoding="utf-8")
an = d.analytics(days=7, now=day0)
assert an["days"] == 7 and len(an["hourly"]) == 24, an.keys()
assert sum(h["inquiries"] for h in an["hourly"]) >= 2 and sum(h["settlements"] for h in an["hourly"]) == 1, an["hourly"]
assert an["funnel"]["inquiries"] >= 2 and an["funnel"]["settlements"] == 1, an["funnel"]
assert any(x["sku"] == "A" and x["revenue"] == 500 for x in an["sku_efficiency"]), an["sku_efficiency"]
assert an["customer_health"]["tiers"]["regular"] == 1 and len(an["customer_health"]["affinity_bins"]) == 5, an["customer_health"]
assert an["agent_roi"]["tokens_total"] >= 120000 and len(an["agent_roi"]["daily"]) >= 1, an["agent_roi"]
assert "action_items" in an["overview"] and an["overview"]["onchain_verified"] == 1, an["overview"]

# Empty directory resilience
empty_tmp = Path(tempfile.mkdtemp(prefix="owner-desk-empty-"))
old_R, old_S, old_L = d.R, d.STATE, d.LEDGER
try:
    d.R, d.STATE, d.LEDGER = empty_tmp, empty_tmp / ".kit" / "desk_state.json", empty_tmp / ".kit" / "desk_ledger.json"
    d._chain["value"] = None
    an0 = d.analytics(days=7, now=day0)
    assert len(an0["hourly"]) == 24 and an0["sku_efficiency"] == [] and an0["funnel"]["settlements"] == 0, an0
    assert d.preferences()["items"] == []
finally:
    d.R, d.STATE, d.LEDGER = old_R, old_S, old_L
print("analytics ok")

# 12-11 Top-10 turnaround: daily pay ceiling allows 5M+ and auto_pct only widens max_pay_per_day
cleaned_5m = d.clean_limits({
    "mode": "fixed",
    "max_pay_per_day": 5_000_000,
    "max_pay_per_call": 100_000,
    "min_balance": 3_500_000,
    "max_loss_per_day": 30_000,
})
assert cleaned_5m["max_pay_per_day"] == 5_000_000, cleaned_5m
assert cleaned_5m["max_pay_per_call"] == 100_000, cleaned_5m
assert cleaned_5m["min_balance"] == 3_500_000, cleaned_5m
auto_150 = d.clean_limits({"mode": "auto", "auto_pct": {"max_pay_per_day": 150.0, "max_pay_per_call": 10.0, "max_loss_per_day": 0.6}})
assert auto_150["auto_pct"]["max_pay_per_day"] == 150.0, auto_150
for bad_pct in ({"max_pay_per_call": 25.0}, {"max_pay_per_day": 250.0}):
    try:
        d.clean_limits({"auto_pct": bad_pct})
        raise AssertionError(f"accepted out-of-range auto_pct {bad_pct}")
    except ValueError:
        pass
print("daily_limit_bounds ok")
