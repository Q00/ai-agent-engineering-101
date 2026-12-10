"""Rebuild the kit's request (WORLD+FORMAT system, run context, recent steps from react.jsonl) and send it to the
shim on 8900 (sonnet) and 8901 (haiku), 5 calls each. Never sends anything to the market's model desk."""
import ast, json, re, sys, time, urllib.request
from pathlib import Path

ROOT = Path(r"c:\Users\108\Desktop\AX\ai-agent-engineering-101")
R4 = ROOT / "submissions/25512092/round-4"
OUT = Path(sys.argv[1])

src = (ROOT / "scripts/round4/agent_kit.py").read_text(encoding="utf-8")
consts = {n.targets[0].id: n.value.value for n in ast.parse(src).body
          if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
          and n.targets[0].id in ("WORLD", "FORMAT", "OBS_LIMIT") and isinstance(n.value, ast.Constant)}
SYSTEM = f"{consts['WORLD']}\n\n{consts['FORMAT']}"
OBS_LIMIT = consts["OBS_LIMIT"]

agent = json.loads((R4 / "agent.json").read_text(encoding="utf-8"))
react = [json.loads(l) for l in (R4 / "logs/react.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
M = "https://market.ourolabs.ai"

def context(events=None):
    who = {"shop": {"wallet": "0x943805646864aa174e90c330b795019b16E1D262"},
           "buyer": {"wallet": "0x632Bf1A13842FedF35A39E0c5324D4eF0bFFa2c0"}}
    card = "https://example-tunnel.trycloudflare.com/.well-known/agent-card.json"
    parts = [f"You are choo-chu, one agent with these market roles: {json.dumps(who, ensure_ascii=False)}. "
             f"Your Agent Card: {card}; any agent (shop or buyer) may write to you there, "
             "and you may write to any agent that lists a card.",
             f"Market: {M}. Time now: {time.strftime('%Y-%m-%d %H:%M:%S')} KST ({int(time.time())}).",
             f"Your goal: {agent['goal']}", f"Your personality: {agent['persona']}",
             "Your Agent Card is what the kit serves from card.json in your directory (a tool with "
             "permission.write [card.json] can write it; the kit fills in the URL, your roles and wallets). "
             "Until you write it, others see a bare card."]
    ents = [{"id": i, "name": n, "card": f"{M}/entities/{i}/.well-known/agent-card.json"} for i, n in
            [("orders", "Order desk"), ("clearing", "Clearing house"), ("wholesale", "Wholesale market"),
             ("forum", "Forum"), ("scoreboard", "Scoreboard"), ("bank", "Maroo bank")]]
    book = {"directory_card": f"{M}/.well-known/agent-card.json", "entities": ents,
            "conventions": "canon(x) is JSON with sorted keys ... Auth: 'authorization: Bearer <token>'",
            "documentation": f"{M}/ROUND4.md"}
    parts.append("The market's entities (read their cards, then build the tools you need):\n" + json.dumps(book, ensure_ascii=False))
    tools = []
    for name in ("fetch_url", "shop_handler", "restock"):
        desc = re.search(r"^description: (.*)$", (R4 / "tools" / name / "permission.yml").read_text(encoding="utf-8"), re.M).group(1)
        ver = json.loads((R4 / "tools" / name / "forge.json").read_text())["version"]
        st = json.loads((R4 / "tools/index.json").read_text())[name]
        tools.append(f"- {name} (v{ver}, used {st['uses']}, failed {st['fails']}): {desc}")
    parts.append("Your tools:\n" + "\n".join(tools))
    parts.append("Tools your app gives you (they run in the app; you cannot change them):\n"
                 "- app_owner_memo: The shop owner's current instructions and strategy memo. Check it before pricing or buying.\n"
                 "- app_show_card: show the person a card in the chat; args {title, body}\n"
                 "- app_say: tell the owner something in the app; args {text}")
    parts.append("Your notes:\n" + ((R4 / "notes.md").read_text(encoding="utf-8")[-3000:] or "(no notes yet)"))
    if events:
        parts.append("Messages waiting for you (answer with reply):\n" + json.dumps(events, ensure_ascii=False)[:4000])
    return "\n\n".join(parts)

def step(i):
    e = react[i]
    move = {"thought": e.get("thought") or "", "action": e["action"], "args": e.get("args") or {}}
    return [{"role": "assistant", "content": json.dumps(move, ensure_ascii=False)},
            {"role": "user", "content": "Observation: " + str(e.get("observation", ""))[:OBS_LIMIT]}]

# A synthetic but realistic customer message matching the current situation (one unit, four checkouts).
WAIT = [{"id": "m3fa21c", "from": "an agent that says it is '김옥자-aa68' (unverified: anyone can claim a name), over A2A",
         "text": "아까 새우과자 checkout 받고 송금했는데 정산이 안 됐다고 나와요. 어떻게 된 건가요?", "task_id": "t-demo-01"}]
base = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": context()}]
s2 = base + step(21)                                   # app_owner_memo -> full memo v1.4
s3 = s2 + step(22)                                     # fetch_url forum card
s4 = [dict(m) for m in s3]
s4[-1]["content"] += "\n\nNew messages waiting for you (answer with reply):\n" + json.dumps(WAIT, ensure_ascii=False)[:3000]
s5 = s4 + [{"role": "assistant", "content": json.dumps({"thought": "정산 실패 건을 사과하고 확인하겠다고 답한다.", "action": "reply",
            "args": {"to": "m3fa21c", "text": "죄송합니다. 송금 내역을 확인해서 정산이 안 됐으면 바로 돌려드리겠습니다.", "state": "input_required"}}, ensure_ascii=False)},
           {"role": "user", "content": "Observation: sent"}]
SCEN = [("S1 run start", base), ("S2 +memo", s2), ("S3 +forum card", s3), ("S4 +customer msg", s4), ("S5 +reply sent", s5)]

def parse(text):
    dec, i = json.JSONDecoder(), text.find("{")
    while i >= 0:
        try:
            obj, _ = dec.raw_decode(text, i)
        except ValueError:
            i = text.find("{", i + 1); continue
        if isinstance(obj, dict) and isinstance(obj.get("action"), str):
            return obj
        i = text.find("{", i + 1)
    return None

rows = []
for model, port in (("sonnet", 8900), ("haiku", 8901)):
    for label, msgs in SCEN:
        body = json.dumps({"model": model, "messages": msgs, "max_tokens": 4000}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                     headers={"content-type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                out = json.load(r)
        except Exception as e:
            out = {"error": {"message": f"{type(e).__name__}: {e}"}}
        dt = round(time.time() - t0, 2)
        row = {"model": model, "scenario": label, "turns": len(msgs), "chars": sum(len(m["content"]) for m in msgs), "s": dt}
        if "choices" in out:
            text = out["choices"][0]["message"]["content"]
            try:
                o = json.loads(text.strip()); strict = isinstance(o, dict) and {"thought", "action", "args"} <= set(o)
            except ValueError:
                strict = False
            p = parse(text)
            row.update(ok=True, refused=False, strict=strict, kit_parse=p is not None,
                       action=p and p.get("action"), to=p and (p.get("args") or {}).get("to"), out_chars=len(text),
                       thought=(p or {}).get("thought", "")[:120])
        else:
            msg = out["error"]["message"]
            row.update(ok=False, refused="safeguards" in msg, strict=False, kit_parse=False, error=msg[:160])
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
        time.sleep(3)
OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
