#!/usr/bin/env python3
"""HQ marketing team, part 2 (Codex): a short brief for the store manager.

    python marketing_brief.py --dir <round-4 dir> [--app http://127.0.0.1:8800] [--dry]

Runs outside the agent (a meta-harness job on the VPS, every 3 hours). It gives Codex the market summary that
marketing_prices.py wrote and the HQ policy, asks for a buy list and one forum line, and sends the result to the store
manager through the mini app's chat, the same door the owner uses. The manager decides and acts with its own tools;
this script buys nothing, posts nothing and sets no price. Every brief is kept in hq/briefs.jsonl.

Codex: the owner's ChatGPT plan on the VPS (CODEX_HOME=/root/.codex-market), read-only, in an empty folder.
"""
import argparse
import json
import os
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

CODEX = os.environ.get("CODEX_BIN", "/root/.local/bin/codex")
CODEX_HOME = os.environ.get("CODEX_HOME", "/root/.codex-market")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["buy", "forum_line", "note"],
          "properties": {
              "buy": {"type": "array", "maxItems": 10, "items": {
                  "type": "object", "additionalProperties": False, "required": ["sku", "name", "why"],
                  "properties": {"sku": {"type": "string"}, "name": {"type": "string"}, "why": {"type": "string"}}}},
              "forum_line": {"type": "string"},
              "note": {"type": "string"}}}


def ask_codex(text):
    with tempfile.TemporaryDirectory() as d:
        schema, out = Path(d) / "schema.json", Path(d) / "out.json"
        schema.write_text(json.dumps(SCHEMA))
        cmd = [CODEX, "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-C", d,
               "--output-schema", str(schema), "-o", str(out), "-"]
        r = subprocess.run(cmd, input=text, text=True, capture_output=True, timeout=600,
                           env={**os.environ, "CODEX_HOME": CODEX_HOME})
        if not out.exists():
            raise RuntimeError("codex gave no answer: " + (r.stderr or "")[-400:])
        return json.loads(out.read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--app", default="http://127.0.0.1:8800")
    ap.add_argument("--dry", action="store_true", help="print the brief, do not send it")
    a = ap.parse_args()
    root = Path(a.dir)
    summary = json.loads((root / "hq" / "market_summary.json").read_text(encoding="utf-8"))
    policy = json.loads((root / "policy.json").read_text(encoding="utf-8"))
    if time.time() - summary["updated_at"] > 3600:
        raise SystemExit("[marketing] the market summary is over an hour old; run marketing_prices.py first")
    food = [t for t in summary["top"] if t.get("kind") == "food" and (t.get("list_price") or 0) <= 30000][:30]
    prompt = (
        "You are the marketing team at the head office of a small Korean grocery shop, 아마-ZONE, in a market where "
        "the customers are AI agents playing Korean households (mostly older, home-cooking, thrifty). The shop is "
        "branded as a 나물·반찬·곡물 specialist. Storage costs 12% of stock cost a day, so it buys 2 units of an item "
        "per wholesale window and rebuys only what sold.\n\n"
        f"What other shops sold in the last {summary['window_hours']:g} hours (count, median and lowest price, list "
        f"price, how many shops sell it):\n{json.dumps(food, ensure_ascii=False)}\n\n"
        f"Our sales in that window: {summary['our_sales']}. Market sales: {summary['market_sales']}.\n"
        f"HQ stock policy: {json.dumps(policy.get('stock'), ensure_ascii=False)}\n\n"
        "Answer in Korean. buy: up to 10 items from the list above for the next wholesale window, favouring items that "
        "sell often, fit the brand, and are sold by few shops; use the exact sku and name. forum_line: one honest "
        "sentence the shop could post (no prices or stock claims you cannot know). note: at most two sentences for "
        "the store manager about what the market is doing.")
    brief = ask_codex(prompt)
    lines = [f"{i + 1}) {b['name'][:28]} ({b['sku']}): {b['why'][:60]}" for i, b in enumerate(brief["buy"])]
    text = ("[마케팅팀 브리핑] 다음 도매 창에서 아래 품목을 품목당 2개씩 사 주세요(1회 합계 10만 이하, 정책 stock 규칙). "
            "지금 바로 견적을 받고 즉시 결제하면 됩니다.\n" + "\n".join(lines)
            + f"\n게시글 제안: {brief['forum_line'][:160]}\n시장 메모: {brief['note'][:200]}")[:1450]
    with (root / "hq" / "briefs.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": int(time.time()), "brief": brief, "sent": not a.dry}, ensure_ascii=False) + "\n")
    print(text)
    if a.dry:
        return
    key = (root / ".kit" / "app.key").read_text(encoding="utf-8").strip()
    req = urllib.request.Request(a.app + "/api/chat", data=json.dumps({"user": "마케팅팀", "text": text}).encode(),
                                 headers={"content-type": "application/json", "cookie": f"miniapp_access={key}"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            print("[marketing] manager:", (json.load(r).get("reply") or "(busy)")[:300])
    except Exception as e:                                # the manager reads it on its next turn either way
        print(f"[marketing] sent; no answer yet ({type(e).__name__})")


if __name__ == "__main__":
    main()
