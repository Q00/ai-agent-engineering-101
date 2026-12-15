#!/usr/bin/env python3
"""Send the user-approved info desk offer to one shop over A2A, once, and record its answer (user 11-26 07:50).

    .venv/bin/python ops/outreach.py <shop name> [<shop name> ...]
    .venv/bin/python ops/outreach.py --followup <shop>   the approved follow-up text, outreach/followup-<shop>.txt, once

The text is state/infodesk/outreach/<shop>.txt (ops/infodesk.py writes it from the text the user approved at 07:45,
with the shop's board rank filled in). The message goes the way a customer writes to a shop (A2A 1.0 SendMessage,
metadata.from = our name). A shop answers in the same call, or later by writing to us. Each send and each answer
goes to logs/outreach.jsonl; an answer also goes to state/infodesk/contacts.jsonl, which watch pushes to the phone.
A shop already in early_offer.json "sent" is skipped: one message per shop.
"""
import json
import re
import sys
import time
import uuid
from pathlib import Path

import httpx

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402


def send(cfg, shop, followup=False):
    d = cfg["dir"] / "state" / "infodesk"
    eo = S.read_json(d / "early_offer.json", {}) or {}
    if not eo.get("approved"):
        return {"shop": shop, "skipped": "the user has not approved the text"}
    if shop not in (eo.get("shops") or []):
        return {"shop": shop, "skipped": "not on the early offer list"}
    safe = re.sub(r"[^0-9A-Za-z가-힣_-]", "_", shop)
    if followup:                                     # one approved follow-up per shop (user 11-26: the masked diagnosis)
        if shop in (eo.get("followup") or {}):
            return {"shop": shop, "skipped": "follow-up already sent", "at": eo["followup"][shop]}
        text = (d / "outreach" / f"followup-{safe}.txt").read_text(encoding="utf-8").strip()
    else:
        if shop in (eo.get("sent") or {}):
            return {"shop": shop, "skipped": "already sent", "at": eo["sent"][shop]}
        text = (d / "outreach" / f"{safe}.txt").read_text(encoding="utf-8").strip()
    c = httpx.Client(timeout=30, headers={"user-agent": "yms979-shop"})
    agents = c.get(f"{cfg['market']}/api/agents").json()
    a = next((x for x in (agents.get("agents") if isinstance(agents, dict) else agents) if x.get("name") == shop), None)
    if not a or not a.get("card"):
        return {"shop": shop, "skipped": "no agent card"}
    card = c.get(a["card"], timeout=20).json()
    url = (card.get("supportedInterfaces") or [{}])[0].get("url") or card.get("url")
    msg = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": text}], "metadata": {"from": cfg["name"]}}
    t0 = time.time()
    row = {"t": int(t0), "shop": shop, "url": url, "text": text, "kind": "followup" if followup else "offer"}
    try:
        r = c.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": msg}},
                   headers={"A2A-Version": "1.0"}, timeout=150)
        res = r.json()
        task = (res.get("result") or {}).get("task") or res.get("result") or {}
        said = " ".join(p.get("text", "") for p in ((task.get("status") or {}).get("message") or {}).get("parts", []))
        row.update(status=r.status_code, ms=int((time.time() - t0) * 1000), state=(task.get("status") or {}).get("state"),
                   answer=said[:2000], error=res.get("error"))
    except Exception as e:  # noqa: BLE001
        row.update(error=f"{type(e).__name__}: {e}")
    with open(cfg["dir"] / "logs" / "outreach.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    eo.setdefault("followup" if followup else "sent", {})[shop] = int(t0)
    (d / "early_offer.json").write_text(json.dumps(eo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if row.get("answer"):
        with open(d / "contacts.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "shop": shop, "text": row["answer"][:500], "via": "outreach reply"}, ensure_ascii=False) + "\n")
    return row


if __name__ == "__main__":
    cfg = S.config()
    fu = "--followup" in sys.argv
    for shop in [a for a in sys.argv[1:] if a != "--followup"]:
        r = send(cfg, shop, followup=fu)
        print(json.dumps({k: v for k, v in r.items() if k != "text"}, ensure_ascii=False))
