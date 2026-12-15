"""Exercise staged buy through the kit's normal tool runner without market writes."""
import json
import os
import re
import shutil
import subprocess
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

# Only the original simulated open-market cases run on the previous day.
# The process that launches them and production tools keep the real clock.
_LEGACY_OFFSET = time.time()-1797145200.0

def _legacy_time():
    return time.time()-_LEGACY_OFFSET  # 2026-12-13 16:00 KST + test elapsed time


_LEGACY_RUNNER = ("import sys,time,runpy;sys.argv=sys.argv[1:];"
                  "real=time.time;time.time=lambda:real()-"+str(_LEGACY_OFFSET)+";"
                  "runpy.run_path(sys.argv[0],run_name='__main__')")


RICE = "G08f8a849"
TRIAL = "G99887766"
TRIAL_PRODUCT = {"sku": TRIAL, "kind": "goods", "name": "유한젠 세탁세제", "list_price": 9000}
MIXED = {"items": [{"sku": RICE, "qty": 2}, {"sku": "G380d677e", "grade": "1+", "qty": 1}]}
DATA = ("policy.json", "catalog.json", "trend.json", "regulars.json", "asks.json",
        "reserved.json", "book.jsonl", "look.json", "look_windows.jsonl", "restock.json", "prices.json")


def copy_file(source, destination, *, required=True):
    if source.is_symlink() or (required and not source.is_file()):
        raise ValueError(f"unsafe or missing buy check input: {source.name}")
    if source.is_file():
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)


@contextmanager
def market():
    state = {"window": {}, "requests": [], "unexpected": [], "positive": False,
             "units": [], "simulated_payments": 0, "quote": None, "trial": False}

    class MockMarket(BaseHTTPRequestHandler):
        def send_json(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/api/restock":
                self.send_json(200, state["window"])
            elif self.path.startswith("/api/forum?"):
                self.send_json(200, [])
            elif self.path == "/api/inventory":
                self.send_json(200, {"units": state["units"], "balance": 100_000})
            elif self.path == "/api/catalog" and state["positive"]:
                catalog = [{"sku": RICE, "kind": "food", "list_price": 25000, "name": "새청무 쌀 5kg"}]
                self.send_json(200, catalog + ([TRIAL_PRODUCT] if state["trial"] else []))
            else:
                state["unexpected"].append(self.path)
                self.send_json(400, {"error": "unexpected market read"})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if (state["positive"] and self.path == "/simulated-signer"
                    and body.get("op") == "pay" and body.get("role") == "shop"
                    and body.get("cap") == "offline" and state["quote"]):
                state["simulated_payments"] += 1
                self.send_json(200, {"result": "0x" + "0" * 64})
                return
            if (state["positive"] and self.path == "/api/supply" and state["quote"]
                    and body == {"quote": state["quote"]["quote"], "tx_hash": "0x" + "0" * 64}):
                state["units"].extend(state["quote"]["units"])
                state["quote"] = None
                self.send_json(200, {})
                return
            valid = (body.get("sku") == RICE and type(body.get("qty")) is int and 1 <= body["qty"] <= 20
                     or state["trial"] and body == {"sku": TRIAL, "qty": 1})
            if self.path != "/api/supply" or not valid:
                state["unexpected"].append(self.path)
                self.send_json(400, {"error": "payment, settlement or unexpected quote blocked"})
                return
            key = (state["window"].get("opens_at"), body.get("sku"), body.get("qty"))
            if not state["positive"] and state.get("negative_key") == key:
                self.send_json(429, {"wait": 180})
                return
            state["requests"].append(body)
            if state["positive"]:
                sequence = len(state["units"])
                if body["sku"] == TRIAL:
                    unit = dict(TRIAL_PRODUCT, unit="fixture-trial", grade="B", cost=10000)
                else:
                    unit = {"unit": f"fixture-rice-{sequence}", "sku": RICE, "grade": "AB"[sequence % 2],
                            "kind": "food", "name": "새청무 쌀 5kg", "cost": 9000,
                            "expires_at": _legacy_time() + 172800}
                state["quote"] = {"quote": f"fixture-{sequence}", "total": unit["cost"],
                                  "pay": {"to": "0x" + "0" * 40, "wei": 0}, "units": [unit]}
                self.send_json(402, state["quote"])
                return
            state["negative_key"] = key
            self.send_json(402, {"quote": "mock", "total": 23_000,
                                 "pay": {"to": "0x" + "0" * 40, "wei": 10**18},
                                 "units": [{"sku": RICE, "grade": "A", "kind": "food",
                                            "cost": 23_000, "expires_at": _legacy_time() + 172800}]})

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), MockMarket) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield state, f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def run_check(live, meta, staged, root, python, runner, mark, *, verify_pricing=False, verify_trial=False):
    """Use installed-style files, real permissions, and the runner's run mode."""
    from forge_runner import parse_permission

    agent = root / "agent"
    source = staged / "toolsrc"
    shop_identity = {}
    explicit_pricing = "가격 확인 필요" in (source / "buy/logic.py").read_text()
    delayed_pricing = "fallback_after" in (source / "look/logic.py").read_text()
    tools = ("buy", "restock", "look", "note", "inventory_sync")
    if verify_pricing:
        tools += ("price_rule", "shop_desk", "demand_map", "price", "forum_watch")
    for tool in tools:
        copy_file(source / tool / "logic.py", agent / "toolsrc" / tool / "logic.py")
    for name in DATA:
        copy_file(live / "data" / name, agent / "data" / name,
                  required=name in {"policy.json", "catalog.json", "trend.json", "regulars.json", "asks.json"})
    # Supply is fictional. Keep the ledger and policy but stabilize the rice
    # benchmark and clear only its previous quote cooldown in this copy.
    trend_file = agent / "data/trend.json"
    trend = json.loads(trend_file.read_text())
    trend["prices"][RICE] = {grade: {"median": price, "n": 20}
                             for grade, price in (("A", 18000), ("B", 16000), ("C", 14000))}
    trend_file.write_text(json.dumps(trend))
    (agent/"data/market_comparisons.json").write_text(json.dumps({
        "as_of":int(_legacy_time()),"coverage_72h":True,
        "prices":{RICE:{grade:dict(row,hours=24,p25=row["median"]) for grade,row in trend["prices"][RICE].items()}}}))
    negative_one={"sku":RICE,"qty":1}
    negative_mixed={"items":[negative_one,MIXED["items"][1]]}
    restock = agent / "data/restock.json"
    if restock.exists():
        last = json.loads(restock.read_text())
        last.get("quote_retry", {}).pop(RICE, None)
        restock.write_text(json.dumps(last))
    for helper in ("standing_buy.py", "supply_clock.py", "assortment.py"):
        copy_file(meta / "harness" / helper, root / "meta/agent/harness" / helper,
                  required=helper != "assortment.py")
    entry_points = ("buy", "note", "look", "shop_desk", "price") if verify_pricing else ("buy", "note")
    for tool in entry_points:
        copy_file(source / tool / "logic.py", agent / "tools" / tool / "logic.py")
        # Grant only loopback through the runner's wallet endpoint. The endpoint
        # rejects all wallet calls. Keep the staged write and identity grants.
        permission = json.loads((source / tool / "meta.json").read_text())["permission_yml"]
        text = re.sub(r"(?m)^([ \t]*network:).*$", r"\1 []", permission)
        (agent / "tools" / tool / "permission.yml").write_text(text)
        grants = parse_permission(text).get("permission") or {}
        shop_identity[tool] = "shop" in (grants.get("identity") or [])

    with market() as (mock, url):
        def invoke(name, args, label):
            req = {"root": str(agent), "market": url, "name": "offline-buy-check",
                   "entities": ["shop"], "tokens": {"shop": "offline"} if shop_identity[name] else {},
                   "signer": url + "/simulated-signer", "cap": "offline"}
            req["args"] = args
            proc = subprocess.run([python, "-I", "-c", _LEGACY_RUNNER, runner, str(agent / "tools" / name), "run"],
                                  cwd=agent, input=json.dumps(req), capture_output=True,
                                  timeout=30, text=True, encoding="utf-8",
                                  env={"PATH": os.defpath, "PYTHONIOENCODING": "utf-8",
                                       "NO_PROXY": "127.0.0.1"})
            result_line = next((line[len(mark):] for line in reversed(proc.stdout.splitlines())
                                if line.startswith(mark)), None)
            result = json.loads(result_line) if result_line else {}
            if proc.returncode or not result.get("ok"):
                raise ValueError(f"buy runner {label}: {result.get('error') or proc.stderr[-300:] or 'no result'}")
            if mock["unexpected"]:
                raise ValueError(f"buy runner {label}: blocked unexpected market or wallet call")
            return result["result"]

        def expect(condition, label, result):
            if not condition:
                raise ValueError(f"buy runner {label}: {str(result)[:220]}")

        def opened():
            now = int(_legacy_time())
            previous_open = mock["window"].get("opens_at", now)
            opens = min(now - 5, previous_open - 1)
            mock["window"] = {"open": True, "opens_at": opens, "closes_at": opens + 180}

        def closed():
            now = int(_legacy_time())
            mock["window"] = {"open": False, "opens_at": now + 300, "closes_at": now + 480}

        opened()
        result = invoke("buy", {"items": [negative_one]}, "open")
        expect(len(mock["requests"]) == 1 and "견적 1개" in result and "확정 0개" in result, "open", result)
        if verify_pricing:
            duplicate = invoke("buy", {"items": [{"sku": RICE, "qty": 1, "grade": "B"}]}, "duplicate rejected quote")
            expect(len(mock["requests"]) == 1 and "동일 견적 재요청 생략" in duplicate,
                   "duplicate rejected quote", duplicate)
            opened()
        result = invoke("buy", negative_mixed, "bad item")
        expect(len(mock["requests"]) == 2 and "견적 1개" in result and "1+" in result, "bad item", result)
        closed()
        result = invoke("buy", negative_mixed, "closed")
        expect(len(mock["requests"]) == 2 and "다음 창 예약으로 저장" in result, "closed", result)
        result = invoke("buy", {"mode": "cancel"}, "cancel")
        expect(result.startswith("OK"), "cancel", result)
        result = invoke("buy", {"mode": "reserve", "items": [negative_one], "repeat": True}, "reserve")
        order_file = agent / "data/standing_buy/order.json"
        order = json.loads(order_file.read_text())
        expect(result.startswith("OK") and order["pending"]["repeat"], "reserve", result)
        opened()
        # Advance only the copied reservation clock to the mocked opening.
        order["pending"]["opens_at"] = mock["window"]["opens_at"]
        order_file.write_text(json.dumps(order))
        result = invoke("note", {"text": "offline buy check"}, "dispatch")
        execution = json.loads(order_file.read_text())["last_run"]
        expect(len(mock["requests"]) == 3 and "견적 1개" in execution.get("detail", "")
               and "확정 0개" in execution["detail"], "dispatch", result)
        invoke("note", {"text": "offline buy check"}, "dispatch duplicate")
        expect(len(mock["requests"]) == 3, "dispatch duplicate", result)
        cases = ["open", "bad item", "closed", "cancel", "reserve", "dispatch", "dispatch duplicate"]
        if verify_pricing:
            if explicit_pricing:
                opened()
                preview = invoke("buy", {"mode": "preview", "items": MIXED["items"][:1]}, "no-payment preview")
                expect("미리보기" in preview and not mock["simulated_payments"], "no-payment preview", preview)
                cases.append("no-payment preview")
            opened()
            mock["positive"] = True
            result = invoke("buy", {"items": [{"sku": RICE, "qty": 2}]}, "settled units")
            marker = "가격 확인 필요" if explicit_pricing else "누락 가격 2개 등록"
            expect("매입 확정 2개" in result and marker in result and "A 1개 B 1개" in result, "settled units", result)
            price_path = agent / "data/prices.json"
            if explicit_pricing:
                for unit in mock["units"]:
                    expect(unit["unit"] not in json.loads(price_path.read_text()), "buy does not select price", result)
                    price_result = invoke("price", {"sku": RICE, "grade": unit["grade"], "credits": 13000}, "explicit price")
                    expect(price_result.startswith("OK"), "explicit price", price_result)
            prices = json.loads(price_path.read_text())
            expect(len(mock["units"]) == 2 and mock["simulated_payments"] == 2, "simulated settlement", result)
            for unit in mock["units"]:
                inquiry = {"claimed_from": "fixture-prices",
                           "text": f"쌀 5kg {unit['grade']}등급 재고와 가격 문의만 합니다. 결제서는 보내지 마세요."}
                desk = invoke("shop_desk", inquiry, "shop desk offers priced rice")
                # An inquiry without checkout may go to the mind. Exercise its
                # rule fallback so both paths still prove the actual offer price.
                if desk.get("defer") is True:
                    expect(desk == {"defer": True}, "clean desk defer", desk)
                    desk = invoke("shop_desk", dict(inquiry, mode="fallback"), "desk inquiry fallback")
                    cases.append("deferred inquiry fallback " + unit["grade"])
                expect(not desk.get("defer") and not desk.get("data") and isinstance(desk.get("demand"), dict),
                       "desk answers without checkout", desk)
                found = desk["demand"]
                price = (prices.get(unit["unit"]) or {}).get("price", 0)
                expect(price >= unit["cost"] * 1.03 + 300
                       and found["skus_offered"] == [RICE] and found["prices_offered"] == [price],
                       "shop desk offers priced rice", desk)
            # Lose one price in the copied shop and confirm the next look repairs it.
            unit_id = mock["units"][0]["unit"]
            price_path = agent / "data/prices.json"
            original = prices.pop(unit_id)
            price_path.write_text(json.dumps(prices))
            observed = invoke("look", {}, "look repairs missing price")
            repaired = json.loads(price_path.read_text())
            if "def decision_screen(" in (source / "look/logic.py").read_text():
                for age in (0,301):
                    if age:
                        stock_path = agent / "data/stock.json"
                        current_stock = json.loads(stock_path.read_text())
                        for unit in current_stock["units"]:
                            if unit["unit"] == unit_id:
                                unit["received_at"] = _legacy_time()-age
                        stock_path.write_text(json.dumps(current_stock))
                        observed = invoke("look", {}, "aged price decision")
                    expect("미가격 재고" in observed and 'price {"sku":' in observed
                           and json.loads(price_path.read_text()) == prices, "explicit price only", observed)
                cases.append("fresh and aged prices require model choice")
            elif delayed_pricing:
                expect("미가격 재고" in observed and unit_id not in repaired, "fresh unpriced observation", observed)
                stock_path = agent / "data/stock.json"
                current_stock = json.loads(stock_path.read_text())
                for unit in current_stock["units"]:
                    if unit["unit"] == unit_id:
                        unit["received_at"] = _legacy_time() - 301
                stock_path.write_text(json.dumps(current_stock))
                observed = invoke("look", {}, "aged temporary floor")
                repaired = json.loads(price_path.read_text())
                expect(repaired[unit_id]["rule"] == "temporary_floor" and repaired[unit_id]["price"] >= 9570,
                       "aged temporary floor", observed)
            else:
                expect("누락 가격 등록 1개" in observed and repaired.get(unit_id) == original,
                       "look repairs missing price", observed)
            cases.extend(["duplicate rejected quote", "settled units priced",
                          "shop desk offers priced rice", "look price coverage"])
            if verify_trial:
                opened()
                mock["trial"] = True
                catalog = agent / "data/catalog.json"
                catalog.write_text(json.dumps(json.loads(catalog.read_text()) + [TRIAL_PRODUCT]))
                request = {"items": [{"sku": TRIAL, "qty": 1}]}
                before = len(mock["requests"])
                absent = invoke("buy", request, "no inquiry no trial")
                expect(len(mock["requests"]) == before and "견적 0개" in absent, "no inquiry no trial", absent)
                demand = {"ts": int(_legacy_time()) - 1, "from": "trial-demand", "text": "유한젠 세탁세제 찾습니다.",
                          "q": {TRIAL: 0}, "skus_offered": []}
                with (agent / "data/demand.jsonl").open("a") as file:
                    file.write(json.dumps(demand, ensure_ascii=False) + "\n")
                trial = invoke("buy", request, "demand-backed trial priced")
                expect(len(mock["requests"]) == before + 1 and "매입 확정 1개" in trial and "시험 매입" in trial,
                       "demand-backed trial priced", trial)
                if explicit_pricing:
                    price_result = invoke("price", {"sku": TRIAL, "grade": "B", "credits": 10000}, "trial price floor")
                    expect(price_result.startswith("OK"), "trial price floor", price_result)
                listed = json.loads((agent / "data/prices.json").read_text())["fixture-trial"]["price"]
                expect(listed >= 10600, "trial floor", listed)
                again = invoke("buy", request, "no second trial while held")
                expect(len(mock["requests"]) == before + 1 and "견적 0개" in again,
                       "no second trial while held", again)
                cases.extend(["no inquiry no trial", "demand-backed trial priced", "no second trial while held"])
        if "def confirmation_gate(" in (source / "buy/logic.py").read_text():
            opened()
            now = int(_legacy_time())
            history = [{"opens_at": now - 1200*i, "closes_at": now - 1200*i + 180} for i in range(4, 0, -1)]
            (agent/"data/look_windows.jsonl").write_text("".join(json.dumps(row)+"\n" for row in history))
            cache = root/"meta/agent/cache"
            cache.mkdir(parents=True,exist_ok=True)
            (cache/"ledger_tail.jsonl").write_text(json.dumps(
                {"ts":now-1,"kind":"settle","seq":1,"data":{"shop":"lee-sungsoo","sku":RICE,"grade":"B"}})+"\n")
            copy_file(meta / "sealed_ledger.py", root / "meta/agent/sealed_ledger.py")
            item = {"sku":RICE,"qty":1}
            before = mock["simulated_payments"]
            quotes = len(mock["requests"])
            first = invoke("buy", {"items":[item],"reason":"first is still a hold"}, "confirmation first hold")
            expect("매입 보류" in first and len(mock["requests"])==quotes and mock["simulated_payments"]==before,
                   "confirmation first hold", first)
            state_path = agent/"data/standing_buy/confirmation.json"
            challenge = json.loads(state_path.read_text())[RICE]["id"]
            blank = invoke("buy", {"confirmation":challenge,"reason":" "}, "confirmation blank")
            expect(blank.startswith("FAIL") and mock["simulated_payments"]==before,"confirmation blank",blank)
            actual = invoke("buy", {"confirmation":challenge,"reason":"simulated demand confirmed"}, "confirmation settlement")
            expect("매입 확정 1개" in actual and mock["simulated_payments"]==before+1,
                   "confirmation settlement",actual)
            replay = invoke("buy", {"confirmation":challenge,"reason":"replay"}, "confirmation replay")
            expect(replay.startswith("FAIL") and mock["simulated_payments"]==before+1,"confirmation replay",replay)
            closed()
            reservation = invoke("buy", {"mode":"reserve","items":[item],"repeat":True}, "reservation hold")
            expect("매입 보류" in reservation and mock["simulated_payments"]==before+1,"reservation hold",reservation)
            challenge = json.loads(state_path.read_text())[RICE]["id"]
            invoke("buy", {"confirmation":challenge,"reason":"one reserved try"}, "reservation reason")
            order = json.loads(order_file.read_text())
            expect(order["pending"]["items"][0].get("confirmed_reason")=="one reserved try",
                   "reservation reason",order["pending"]["items"])
            opened()
            order["pending"]["opens_at"] = mock["window"]["opens_at"]
            order_file.write_text(json.dumps(order))
            invoke("note", {"text":"offline confirmed reservation"}, "confirmed reservation dispatch")
            order = json.loads(order_file.read_text())
            expect(mock["simulated_payments"]==before+2 and not order["pending"]["items"][0].get("confirmed_reason"),
                   "confirmed reservation dispatch",order["last_run"])
            opened()
            order["pending"]["opens_at"] = mock["window"]["opens_at"]
            order["pending"]["created"] = mock["window"]["opens_at"]
            order_file.write_text(json.dumps(order))
            standing = invoke("note", {"text":"offline repeat confirmation"}, "repeat requires new confirmation")
            expect(mock["simulated_payments"]==before+2 and "보류 재호출" in standing,
                   "repeat requires new confirmation",standing)
            cases.extend(["confirmation first hold","confirmation blank","confirmation settlement",
                          "confirmation replay","reservation hold","reservation reason",
                          "confirmed reservation dispatch","repeat requires new confirmation"])
    if "def reopen_error(" in (source / "buy/logic.py").read_text():
        # Read staged definitions in a separate process. No wallet or network authority.
        check = """
import json,runpy,time
from unittest.mock import patch,Mock
buy=runpy.run_path("toolsrc/buy/logic.py")
look=runpy.run_path("toolsrc/look/logic.py")
skus=["G08f8a849","Gab7c8b3d","G0746760c"]
start,end=buy["REOPEN_START"],buy["REOPEN_END"]
now=time.time()
if not start<=now<end: now=start+600
rows=[dict(ts=now-1,seq=i,kind="settle",data={"shop":"lee-sungsoo","sku":k}) for i,k in enumerate(skus*24)]
caps=look["reopen_limits"](now,[],rows,[])
view={"live_inventory_units":lambda k:[], "reopen_limits":lambda t,u:caps}
def error(k,n,at=now):
    return buy["reopen_error"]([dict(sku=k,qty=n)],None,at,view=view)
for k in skus:
    assert caps[k][3]>0 and not error(k,1)
    assert error(k,caps[k][3]+1)
    assert error(k,1,end) and error(k,1,end+1)
assert error("G99887766",1)
kit=Mock()
with patch("time.time",return_value=end):
    try: buy["PurchaseWindow"](kit,[dict(sku=skus[0],qty=1)]).pay("mock")
    except buy["PurchaseClosed"]: pass
    else: raise AssertionError("late payment")
kit.pay.assert_not_called()
"""
        subprocess.run([python,"-I","-c",check],cwd=agent,timeout=15,check=True)
        cases.extend(["rice cap","egg cap","tea cap","over cap","other sku","18:00 payment cutoff"])
    return {"cases": cases, "mock_quotes": len(mock["requests"]), "payments": 0,
            **({"simulated_receipts": mock["simulated_payments"], "priced_units_offered": len(mock["units"])}
               if verify_pricing else {})}
