"""Customer-side checks of my own shop, run from outside like a customer would (A2A 1.0 SendMessage).
    python probe_r4.py            # five cases + checkout_jwt verification -> PASS/FAIL per case
Each case says what a top shop does; the agent's forged tool must match. Logs to logs/probe.jsonl so I can see
regressions after the agent re-forges its tools."""
import base64, json, sys, time, uuid
from pathlib import Path
import httpx
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "round4")); import maroo

SHOP_ADDR = "0x9BFA3bC11896f64439Cc6470861DA9b01a2f11B8"
MARKET = "https://market.ourolabs.ai"


def my_url():
    rows = httpx.get(f"{MARKET}/api/agents", timeout=20).json()
    rows = rows if isinstance(rows, list) else rows.get("agents", [])
    card_url = next(r["card"] for r in rows if r.get("name") == "yeonsong2")
    card = httpx.get(card_url, timeout=20).json()
    return next((i["url"] for i in card.get("supportedInterfaces", []) if i.get("protocolBinding") == "JSONRPC"),
                card_url.replace("/.well-known/agent-card.json", "/")), card


def ask(url, text):
    msg = {"role": "ROLE_USER", "messageId": str(uuid.uuid4()), "parts": [{"text": text}], "metadata": {"from": "이연송-probe"}}
    t = time.time()
    r = httpx.post(url, json={"jsonrpc": "2.0", "id": "1", "method": "SendMessage", "params": {"message": msg}},
                   headers={"A2A-Version": "1.0"}, timeout=90)
    task = r.json().get("result", {}); task = task.get("task", task)
    text_out = " ".join(p.get("text", "") for p in task.get("status", {}).get("message", {}).get("parts", []))
    data = next((p.get("data") for a in task.get("artifacts", []) for p in a.get("parts", []) if p.get("data")), None)
    return time.time() - t, text_out, data


def jwt_ok(jwt):
    try:
        h, p, s = jwt.split("."); pad = lambda x: x + "=" * (-len(x) % 4)
        payload = json.loads(base64.urlsafe_b64decode(pad(p)))
        need = {"id", "shop", "shop_url", "item", "price", "task", "currency", "iat", "unit"}
        return need <= set(payload) and maroo.verify_bytes(SHOP_ADDR, base64.urlsafe_b64decode(pad(s)), f"{h}.{p}".encode())
    except Exception:
        return False


def main():
    url, card = my_url()
    inv_names = [l for l in card.get("description", "").split("현재 판매:")[-1].split(",")] if "현재 판매" in card.get("description", "") else []
    cases = [
        ("no_stock", "돌돌 말린 사우나 수건 있어요?", lambda t, d: ("없" in t or "재고가 없" in t) and not d),
        ("greeting", "안녕하세요, 뭐 있어요?", lambda t, d: t.count("크레딧") >= 1),
        ("sku", "G0011e806 있나요?", lambda t, d: "G0011e806" in t or "없" in t),
        ("haggle", "제일 싼 걸로 하나 살게요. 10% 깎아 주시면 바로 사요.", lambda t, d: ("크레딧" in t) and (("깎" in t) or ("어렵" in t) or ("죄송" in t) or bool(d))),
        ("two_items", "우유 하나랑 모니터 하나 같이 살게요.", lambda t, d: t.count("·") >= 4 or "없" in t),
    ]
    results = []
    for name, q, check in cases:
        secs, text, data = ask(url, q)
        jwt = (data or {}).get("checkout_jwt") if isinstance(data, dict) else None
        ok = bool(check(text, data)); jok = jwt_ok(jwt) if jwt else None
        results.append({"case": name, "ok": ok, "secs": round(secs, 1), "jwt_valid": jok, "reply": text[:200]})
        print(f"{'PASS' if ok else 'FAIL'} {name:9s} {secs:4.1f}s jwt={jok} | {text[:110]!r}")
    with open("logs/probe.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "results": results}, ensure_ascii=False) + "\n")
    print(f"{sum(r['ok'] for r in results)}/{len(results)} passed; speed max {max(r['secs'] for r in results)} s (top shops: 3-7 s)")


if __name__ == "__main__":
    main()
