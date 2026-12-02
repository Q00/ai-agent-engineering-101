#!/usr/bin/env python3
"""HQ 컨설팅 (Codex): read the shop's numbers, say what is wrong, propose at most three changes, and judge the last ones.

    python consult.py --dir <round-4 dir> [--reason "..."] [--dry]

The slow half of the two-speed loop: code watches every 20 minutes (metrics.py) and this model looks every 3 hours,
or at once when an alarm rings. It replaces the 3-hourly marketing brief (which told the branch manager what to buy;
buying is a rule now). Codex runs on the owner's ChatGPT plan (CODEX_HOME=/root/.codex-market), read-only, in an
empty folder, and answers in a fixed JSON form.

  observe (metrics.py, code) -> alarm (code) -> diagnose (this) -> approve (owner, in the mini app, when a proposal
  touches policy, prices or limits) -> act (the branch manager, with forge_tool and its tools) -> verify (the next run
  of this script judges each earlier proposal against its own pass line)

It buys nothing, posts nothing, sets no price. It writes hq/consults.jsonl and sends one chat message to the branch
manager through the mini app, the owner's door: '[본사 진단] ...'.
"""
import argparse, json, os, statistics, subprocess, tempfile, time, urllib.request
from pathlib import Path

CODEX = os.environ.get("CODEX_BIN", "/root/.local/bin/codex")
CODEX_HOME = os.environ.get("CODEX_HOME", "/root/.codex-market")
# The six-hour numbers metrics.py really writes. A proposal names one of them as its check, and CODE gives the verdict:
# until 11-26 04:00 the model wrote free-text pass lines about numbers nobody records, and all 34 verdicts were "unclear".
KEYS = ["visits", "quoted", "sales", "revenue", "conversion", "checkout_refused", "no_answer", "missing", "deferred", "share",
        "rank", "reviews", "regulars", "stock_skus", "stock_units", "forum_mentions", "forum_mention_share",
        "cash_net_6h", "cash_net_round", "inv_cost", "expired_6h", "bought_6h", "missing_food", "ab_share",
        "below_cost_sales", "below_cost_loss", "below_cost_recovered"]
F_KEYS = ["f_buy_rate", "f_rival_rate", "f_none_rate", "f_missing_rate", "f_stockout_loss", "f_quote_drop", "f_cheaper_loss", "f_pay_fail", "f_no_quote", "f_other_item", "f_split_loss"]   # hq/funnel.py (where visitors went), judged on its own latest line
KEYS = KEYS + F_KEYS
LEVERS = ["", "core_depth", "needs_trials_per_window", "needs_people"]
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["summary", "verdicts", "proposals"], "properties": {
    "summary": {"type": "string"},
    "verdicts": {"type": "array", "maxItems": 6, "items": {"type": "object", "additionalProperties": False,
                 "required": ["id", "verdict", "why"], "properties": {"id": {"type": "string"}, "verdict": {"type": "string", "enum": ["keep", "revert", "unclear"]}, "why": {"type": "string"}}}},
    "proposals": {"type": "array", "maxItems": 3, "items": {"type": "object", "additionalProperties": False,
                  "required": ["problem", "evidence", "proposal", "team", "kind", "lever", "to", "tool", "pass_line", "stop_line", "check", "needs_approval"],
                  "properties": {"problem": {"type": "string"}, "evidence": {"type": "string"}, "proposal": {"type": "string"}, "team": {"type": "string"},
                                 "kind": {"type": "string", "enum": ["lever", "tool", "policy", "hq_code"]}, "lever": {"type": "string", "enum": LEVERS},
                                 "to": {"type": "number"}, "tool": {"type": "string"},
                                 "pass_line": {"type": "string"}, "stop_line": {"type": "string"}, "needs_approval": {"type": "boolean"},
                                 "check": {"type": "object", "additionalProperties": False, "required": ["metric", "op", "pass_value", "stop_value"],
                                           "properties": {"metric": {"type": "string", "enum": KEYS}, "op": {"type": "string", "enum": [">=", "<="]},
                                                          "pass_value": {"type": "number"}, "stop_value": {"type": "number"}}}}}}}}


def jl(p, n):
    try: lines = Path(p).read_text(encoding="utf-8").splitlines()[-n:]
    except OSError: return []
    out = []
    for line in lines:
        try: out.append(json.loads(line))
        except ValueError: pass
    return out


CASH_KEYS = ("cash_net_round", "cash_net_6h")
def cash_median(rows, t):
    """{key: median} of the round and six-hour cash over the snapshots of the 70 minutes up to t (owner 11-29 23:10, DIAG-6K8):
    a wholesale window pays at once and its sales settle over 20-40 minutes, so one 20-minute snapshot swings by up to
    50,000 (22:21 -48,403, 22:41 +5,898). A key with no snapshot that recent is left out (the caller keeps its own value)."""
    near = [r.get("h6") or {} for r in rows if t - 70 * 60 <= float(r.get("ts") or 0) <= t]
    return {k: int(statistics.median(v)) for k in CASH_KEYS if (v := [h[k] for h in near if h.get(k) is not None])}


assert cash_median([{"ts": 0, "h6": {"cash_net_round": -30097}}, {"ts": 1200, "h6": {"cash_net_round": -48403}},
                    {"ts": 2400, "h6": {"cash_net_round": 5898, "cash_net_6h": 73099}}], 2400) == {"cash_net_round": -30097, "cash_net_6h": 73099}
assert cash_median([{"ts": 0, "h6": {"cash_net_round": 1}}], 10000) == {}          # too old: nothing


def ask_codex(text):
    with tempfile.TemporaryDirectory() as d:
        schema, out = Path(d) / "schema.json", Path(d) / "out.json"
        schema.write_text(json.dumps(SCHEMA))
        r = subprocess.run([CODEX, "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-C", d,
                            "--output-schema", str(schema), "-o", str(out), "-"], input=text, text=True, capture_output=True,
                           timeout=600, env={**os.environ, "CODEX_HOME": CODEX_HOME})
        if not out.exists():
            raise RuntimeError("codex gave no answer: " + (r.stderr or "")[-300:])
        return json.loads(out.read_text(encoding="utf-8"))


def cap_gate(sent_ages, owner):
    """-> (run, note). sent_ages: seconds since each sent diagnosis. Automatic: 12 in 24 h with 2 in the last 6 stops it.
    12-03 (owner '내가 진단을 누르면 예외적으로 실행해'): the owner's press is counted but never stopped; at 12 a day it warns."""
    day, six = sum(1 for x in sent_ages if x < 86400), sum(1 for x in sent_ages if x < 6 * 3600)
    if owner: return True, (f"[consult] 사장님 버튼: 오늘 {day + 1}번째, 상한(12) 초과" if day >= 12 else "")
    if day >= 12 and six >= 2: return False, "[consult] 12 diagnoses in 24 hours and 2 in the last 6 already: skipped"
    return True, ""


assert cap_gate([100] * 12, False)[0] is False and cap_gate([100] * 12, True) == (True, "[consult] 사장님 버튼: 오늘 13번째, 상한(12) 초과")
assert cap_gate([100, 200], True) == (True, "") and cap_gate([100, 200], False) == (True, "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--app", default="http://127.0.0.1:8800")
    ap.add_argument("--reason", default="every 3 hours")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--owner", action="store_true", help="the owner pressed the button: caps warn, never stop (12-03)")
    ap.add_argument("--prompt-only", action="store_true", help="print the prompt and stop (no model call)")
    a = ap.parse_args()
    root = Path(a.dir)
    metrics = jl(root / "hq" / "metrics.jsonl", 9)
    if not metrics:
        raise SystemExit("[consult] no metrics yet; metrics.py runs in the 20-minute HQ job")
    last = metrics[-1]
    if not a.dry:                                         # cost rules: at most 12 diagnoses a day, none while the market stands still
        sent = [time.time() - c["ts"] for c in jl(root / "hq" / "consults.jsonl", 60) if c.get("sent")]
        # 11-27: a burst of 20 by 03:41 shut the diagnosis until 19:28, through a change of strategy. Two in six hours always pass.
        ok, note = cap_gate(sent, a.owner)
        if note: print(note)
        if not ok: raise SystemExit(note)
        if (last.get("h1") or {}).get("market_sales") == 0 and (last.get("h1") or {}).get("sales") == 0:
            raise SystemExit("[consult] no sale on the whole market in the last hour: skipped")
    visits = [v for v in jl(root / "data" / "visits.jsonl", 400)
              if str(v.get("from")) not in ("test", "운영자-점검", "서명-점검", "사장님", "본사-SCM", "None", "") and not str(v.get("from")).startswith(("guest-", "수업-"))]
    odd = [v for v in visits if v.get("result") in ("missing", "defer", "no_answer") or v.get("step") == "fallback"
           or any(w in v.get("text", "") for w in ("거절", "환불", "비싸", "헷갈", "null"))][-14:]
    bought = [v for v in visits if v.get("result") == "quoted"][-6:]
    sample = [{"at": time.strftime("%H:%M", time.gmtime(v["ts"] + 9 * 3600)), "by": v.get("clerk") or v.get("step"), "result": v.get("result"),
               "customer_said": v.get("text", "")[:220], "we_said": (v.get("reply") or "")[:200]} for v in odd + bought]
    policy = json.loads((root / "policy.json").read_text(encoding="utf-8"))
    pol = {k: policy.get(k) for k in ("price", "stock", "promo", "refund", "needs_hq_approval")}
    # Earlier proposals, each with the numbers of the hour it was made in, so that a verdict compares before and after.
    # One is judged only when it is at least 3 hours old (its pass line reads a window of hours) and has no verdict yet;
    # until 11-25 22:00 every run was asked to judge every proposal at once and all 25 verdicts were "unclear".
    fun = jl(root / "hq" / "funnel.jsonl", 1)
    fun = fun[0] if fun and time.time() - fun[0].get("ts", 0) < 2 * 3600 and not fun[0].get("warning") else None   # a short or old count is not evidence
    cmed = cash_median(metrics, float(last.get("ts") or time.time()))   # the proposal's numbers and the code's verdicts read the same median
    snap = lambda m: {**{k: (m.get("h6") or {}).get(k) for k in KEYS}, **({k: (fun.get("metrics") or {}).get(k) for k in F_KEYS} if fun else {}),
                      **(cmed if m is last else {})}
    allc = jl(root / "hq" / "consults.jsonl", 40)
    judged = {v["id"] for c in allc for v in (c.get("answer") or {}).get("verdicts") or [] if v.get("verdict") in ("keep", "revert")}
    now_ts = time.time()
    open_props, code_verdicts, now_h6 = [], [], snap(last)
    for c in allc:
        if not c.get("sent"): continue
        for i, pr in enumerate((c.get("answer") or {}).get("proposals") or []):
            pid = f"{c['ts']}-{i}"
            age = (now_ts - c["ts"]) / 3600
            if pid in judged or age < 3 or age > 24: continue
            ck = pr.get("check")
            if ck and now_h6.get(ck["metric"]) is not None:       # judged by code: the named number, then and now
                v, then = now_h6[ck["metric"]], (c.get("snapshot") or {}).get(ck["metric"])
                up = ck["op"] == ">="
                verdict = ("keep" if (v >= ck["pass_value"] if up else v <= ck["pass_value"]) else
                           "revert" if (v <= ck["stop_value"] if up else v >= ck["stop_value"]) else "unclear")
                code_verdicts.append({"id": pid, "verdict": verdict, "by": "code", "why": f"{pr['proposal'][:40]}… 6시간 {ck['metric']}: 당시 {then} → 지금 {v} "
                                      f"(통과 {ck['op']} {ck['pass_value']}, 중단 {ck['stop_value']})"})
                continue
            open_props.append({"id": pid, "made_at": c.get("at"), "hours_ago": round(age, 1), "numbers_then": c.get("snapshot"),
                               **{k: pr[k] for k in ("problem", "proposal", "pass_line", "stop_line")}})
    open_props = open_props[-4:]
    needs, reviews = {}, {}
    try:                                                  # 리뷰팀's ledgers: what customers could not find, what they wrote about us
        n = json.loads((root / "data" / "needs.json").read_text(encoding="utf-8"))
        needs = {"asked_us_and_we_had_none": n.get("asked_us", [])[:10], "forum_not_found_or_put_off": [r[:4] for r in n.get("forum", [])[:10]]}
        r = json.loads((root / "hq" / "review_summary.json").read_text(encoding="utf-8"))
        reviews = {k: r.get(k) for k in ("members", "wrote_about_us", "bought_and_wrote", "star_reviews")}
        reviews["newest"] = [{"bought": x.get("bought"), "said": x.get("said", "")[:140]} for x in (r.get("newest") or [])[:5]]
    except (OSError, ValueError):
        pass
    sellers = {}
    try: sellers = {k: v for k, v in list(json.loads((root / "data" / "sellers.json").read_text(encoding="utf-8")).get("families", {}).items())[:8]}
    except (OSError, ValueError): pass
    # 11-27: in focus mode buy_plan reads none of the three levers; apply.py moved them and nothing changed. A lever marked
    # inactive is not offered, so the consultant does not spend its one proposal on a number nobody reads.
    try: levers = {k: {x: v[x] for x in ("value", "min", "max", "step", "what")} for k, v in json.loads((root / "hq" / "levers.json").read_text(encoding="utf-8")).items() if not v.get("inactive")}
    except (OSError, ValueError, KeyError): levers = {}
    done = {}
    for e in jl(root / "hq" / "changes.jsonl", 200):
        if e.get("id"): done.setdefault(e["id"], {}).update(e)
    outcomes = [{k: s.get(k) for k in ("at", "event", "source", "kind", "lever", "to", "by", "why", "what", "now_value")} for s in list(done.values())[-14:]]   # event 'human': what people changed (hq/log_change.py)
    st_ = (json.loads((root / "policy.json").read_text(encoding="utf-8")).get("stock") or {})
    strategy = (f"only these SKUs are bought: {st_.get('focus_skus')}; at most {st_.get('focus_max_units')} A/B units of each on the shelf; an SKU is held "
                "when it bought more than it sold in six hours by that many, or has 2 unsold long-dated C units; one unit a window when no A/B is left; "
                "other SKUs are sold off and not rebought. Grade is freshness (life left / shelf life: A 0.8, B 0.45, below is C), so a unit that "
                "waits loses its grade. Buying more is not an option the owner will take; faster turnover, service and C clearance are.") if st_.get("focus_skus") else "no focus list"
    todo = [t.get("what", "")[:120] for t in jl(root / "hq" / "hq_todo.jsonl", 20) if not t.get("done")]
    try: radar = [{k: r.get(k) for k in ("family", "kind", "people_24h", "people_6h", "last_3h", "prev_3h", "market_units", "our_units", "market_sales_24h", "mismatch", "people_now", "sku_mismatch", "trial", "said")}
                  for r in json.loads((root / "hq" / "demand_radar.json").read_text(encoding="utf-8")).get("families", [])[:8]]
    except (OSError, ValueError): radar = []
    reverted = {(p.get("check") or {}).get("metric") for c in allc if time.time() - c.get("ts", 0) < 24 * 3600
                for i, p in enumerate((c.get("answer") or {}).get("proposals") or [])
                if any(v.get("id") == f"{c['ts']}-{i}" and v.get("verdict") == "revert" for cc in allc for v in (cc.get("answer") or {}).get("verdicts") or [])}
    funnel_block = ("funnel 없음 (no fresh count of where visitors went)" if not fun else json.dumps(
        {"at": fun.get("at"), "metrics": fun.get("metrics"), "leaks": (fun.get("leaks") or [])[:4], "lessons": (fun.get("lessons") or [])[-6:],
         "missing_asked": (fun.get("detail") or {}).get("missing_asked"), "rival_shops": (fun.get("detail") or {}).get("rival_shops")}, ensure_ascii=False))
    prompt = (
        "You are the head-office consultant of a small Korean grocery shop, 아마-ZONE, run by an AI agent on a market whose "
        "customers are AI agents playing Korean households. Read the numbers and the samples; find what most holds sales, "
        "service or money back; propose at most three changes. Be concrete and small: one change a branch manager can make "
        "with its tools or by forging a small tool. Do not propose what the numbers do not support.\n\n"
        f"Why you are called now: {a.reason}\n\n"
        "How the shop works: customers write over A2A; a tool answers (rules for a plain question, else one of two manager "
        "models, 점장1 Codex / 점장2 Claude; code writes price, reservation and one signed checkout). HQ code makes a price "
        "sheet, a product DB, a member DB and a buy plan every 20 minutes; the branch manager (an LLM agent) buys at each "
        "wholesale window with a supply tool, posts on the forum every 6 minutes at most, answers complaints. Storage costs "
        "12% of stock cost a day; the sale fee is 1% + 210.\n\n"
        f"Metrics, oldest first (h1 = last hour, h6 = last six hours; managers_6h compares the two managers):\n{json.dumps(metrics, ensure_ascii=False)}\n\n"
        f"Alarms now: {json.dumps(last.get('alarms'), ensure_ascii=False)}\n\n"
        f"Customer messages (odd ones first, then ordinary quotes):\n{json.dumps(sample, ensure_ascii=False)}\n\n"
        f"What other shops advertise (posts, shops, median price by product family):\n{json.dumps(sellers, ensure_ascii=False)}\n\n"
        f"The needs ledger, six hours (asked_us: [what, times, customers]; forum: [family, not found, put off by a short shelf "
        f"life, customers]):\n{json.dumps(needs, ensure_ascii=False)}\n\n"
        f"What customers wrote about us on the forum:\n{json.dumps(reviews, ensure_ascii=False)}\n\n"
        f"Customers we quoted in six hours and what became of them (code, hq/metrics.py lost(): bought, still open, and for the "
        f"rest the reason by their next words; missing_items = what they also asked for and we did not have):\n"
        f"{json.dumps((last.get('h6') or {}).get('lost'), ensure_ascii=False)}\n\n"
        f"The demand radar (the customers' forum over 24 h, by product family: different customers who looked for it, the last "
        f"3 h against the 3 h before, units all shops hold, ours, the market's public sales; trial = an SKU that passes the "
        f"owner's line for a trial):\n{json.dumps(radar, ensure_ascii=False)}\n\n"
        "What the public ranking follows (measured 11-26 over 34 shops, the formula is secret): cash, not sales. Rank "
        "correlates 0.79 with cash surplus (sales in minus shop fee minus supply paid) and 0.11 with the number of sales; "
        "stock on the shelf is cash not yet earned back and 12 units have expired here. So the goal is cash_net_round above "
        "zero while service stays good; a proposal that sells more by buying more is not an improvement unless cash_net_6h "
        "rises. cash_net_round and cash_net_6h are the median of the last hour's three snapshots: the cash swings by up to "
        "about 50,000 at every wholesale window (the window pays at once, its sales settle over 20-40 minutes), so one snapshot "
        f"says little: read the median, now {cmed or 'not available'}, not the single rows below. "
        "They are sales settled minus supply paid; the sales fee, gas, refunds and storage fees are not in them. "
        f"The strategy now (owner, 11-27): {strategy}\n\n"
        "missing counts every request we could not serve; missing_other is non-food (fridges, detergent, pet food), which "
        "this food shop will not stock, so judge the stock by missing_food only. The branch manager did not carry out ten "
        "tool proposals in a row on 11-26: propose at most ONE tool change a run, the one with the largest effect, and say "
        "exactly which function to change and how.\n\n"
        "How a customer chooses a shop (fixed facts): the shop list shows each shop's name, its count of units in stock and "
        "its two newest reviews; the forum shows about the 11 newest posts, first 240 characters; the customer's own memory "
        "of each shop; what a neighbour said. Customers do not read the skills on the shop card.\n\n"
        f"Levers (numbers HQ code may move by one step inside the owner's range, then judge and undo by itself; an empty "
        f"list means none is connected now: then do not propose kind lever at all):\n{json.dumps(levers, ensure_ascii=False)}\n\n"
        f"What happened to earlier proposals (applied / executed / kept / reverted / not_done / rejected, from the change log; "
        f"do not repeat one that was reverted or rejected for the same reason):\n{json.dumps(outcomes, ensure_ascii=False)}\n\n"
        f"HQ code changes already waiting for the owner (do not propose them again):\n{json.dumps(todo, ensure_ascii=False)}\n\n"
        f"HQ policy (only the owner changes it):\n{json.dumps(pol, ensure_ascii=False)[:2600]}\n\n"
        f"Earlier proposals that are now old enough to judge (numbers_then are the six-hour numbers when each was made; "
        f"compare with the newest metrics):\n{json.dumps(open_props, ensure_ascii=False)}\n\n"
        "Answer in Korean. summary: two sentences on the state of the shop, naming which link of the loop is weakest now "
        "(감지, 상품, 상호작용, 평판). verdicts: one for each earlier proposal listed above and none for others: keep when "
        "its pass line is met, revert when its stop line is met, unclear only when the numbers truly cannot tell; give the "
        "then and now numbers you used. proposals: at most three, each with "
        "problem, evidence (the numbers), proposal (what exactly to change), team (세일즈, SCM, 마케팅, 리뷰, VIP, CS, 재경 or 감사), "
        "kind (when the weakest link is 상품 and a lever is listed above and not at the end of its range, one proposal MUST be kind lever; "
        "the owner is away, so prefer what can run without them: 'lever' when one of the levers above fits, with lever "
        "and to = the new value one step from the current one; 'tool' when the branch manager can do it by changing one of "
        "its own tools with forge_tool, with tool = that tool's name, e.g. supply, forumpost, care, deskops, replyform, "
        "clerkprompt; 'policy' only for policy.json numbers, it waits for the owner; 'hq_code' only when an HQ script must "
        "change, it waits for the owner too; when kind is not lever set lever to an empty string and to to 0, when not tool "
        "set tool to an empty string; for rank a lower number is better, so op is <=), "
        "pass_line and stop_line (one sentence each), check (the ONE six-hour number that decides it: metric is one of "
        + ", ".join(KEYS) + "; op >= when the number should rise and <= when it should fall; pass_value and stop_value are "
        "thresholds for that six-hour number three hours from now, set from the newest h6 above; do not propose a change "
        "none of these numbers can show), needs_approval (true when it touches "
        "policy.json, prices, discounts or purchase limits).\n\n"
        "Where visitors went (hq/funnel.py, code: each visit followed for an hour to our sale, another shop's sale or none, with a reason): "
        + funnel_block + "\n"
        "Use it this way: one proposal, at most, aims at the first leak in 'leaks' and names that leak in its proposal text, with a check "
        "metric of the f_ kind that leak moves. The reasons that read '구매 글: …' or '그 가게 글: …' are what a customer's post mentioned, not why they bought: "
        "never use them alone as evidence; the leak names (품목 없음, 우리 품목 품절, 견적 후 이탈, 남이 더 쌈, 견적 못 줌, 결제 실패) are the facts. "
        f"Do not propose again what was reverted in the last 24 hours (metrics reverted: {sorted(x for x in reverted if x)}); if the first leak's "
        "fix was reverted twice, aim at the second. Money rules stay as they are.")
    if getattr(a, "prompt_only", False): return print(prompt)   # to check what goes in, without a model call
    ans = ask_codex(prompt)
    ans["verdicts"] = code_verdicts + [v for v in ans.get("verdicts") or [] if v.get("id") not in {c["id"] for c in code_verdicts}]
    # A freeze (hq/freeze.json {"until": ts}): the diagnosis runs and is kept, but is not sent, so neither apply.py nor the
    # branch manager acts on it and the six-hour verdict has no automatic change mixed in (diagnosis 17-3).
    try: frozen = time.time() < float(json.loads((root / "hq" / "freeze.json").read_text(encoding="utf-8")).get("until") or 0)
    except (OSError, ValueError, TypeError): frozen = False
    # 11-28 21:43 (diagnosis 23): a proposal like this had the branch manager re-forge replyform without its compose function,
    # then replace shopagent with a 33-line tool: no customer got a checkout for 2.5 hours. The serving tool and the small
    # tools it loads (_need('...')) are HQ's to change, with the owner: such a proposal waits, the manager is not asked.
    serving = {"shopagent", "replyform"} | {m for f in (root / "tools").glob("*/logic.py") if ".deprecated" not in f.parts
                                           for call in __import__("re").findall(r"_need\(([^)]*)\)", f.read_text(encoding="utf-8")) for m in __import__("re").findall(r"'(\w+)'", call)}
    for p in ans["proposals"]:
        if p["kind"] == "tool" and (p.get("tool") or "") in serving: p["kind"] = "candidate"   # owner 11-29: forged as cand_<tool>, tested by hq/promote.py, installed only on the owner's yes
    rec = {"ts": int(time.time()), "at": time.strftime("%m-%d %H:%M", time.gmtime(time.time() + 9 * 3600)), "reason": a.reason,
           "answer": ans, "sent": not a.dry and not frozen, "frozen": frozen, "snapshot": snap(last)}
    with (root / "hq" / "consults.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    (root / "app" / "consult.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    lines = [f"[본사 진단] {ans['summary'][:200]}"]
    for v in ans["verdicts"][:4]:
        lines.append(f"지난 제안 판정: {v['verdict']} · {v['why'][:80]}")
    for i, p in enumerate(ans["proposals"]):
        who = {"lever": "본사 코드가 적용합니다. 할 일 없음", "tool": f"지점장: {p.get('tool') or '도구'}를 forge_tool로 수정",
               "policy": "사장님 승인 필요: [승인 요청]으로 올려 주세요", "hq_code": "본사 코드 변경: 사장님 대기. 할 일 없음",
               "candidate": f"지점장: cand_{p.get('tool')} 이름으로 forge_tool (원래 {p.get('tool')}은 건드리지 않는다. handles는 넣지 않는다. 본사가 시험하고 반영은 사장님이 정한다)"}[p["kind"]]
        lines.append(f"제안 {i + 1} [{who}] {p['proposal'][:210]} / 통과선: {p['pass_line'][:80]}")
    lines.append("'지점장'이라고 적힌 제안만 실행해 주세요. 실행 여부는 forge 기록으로 본사가 확인하고, 3시간 뒤 숫자로 판정합니다.")
    text = "\n".join(lines)[:1450]
    print(text)
    if a.dry or frozen:
        print("[consult] kept, not sent" + (" (freeze)" if frozen else ""))
        return
    key = (root / ".kit" / "app.key").read_text(encoding="utf-8").strip()
    req = urllib.request.Request(a.app + "/api/chat", data=json.dumps({"user": "본사-컨설팅", "text": text}).encode(),
                                 headers={"content-type": "application/json", "cookie": f"miniapp_access={key}"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            print("[consult] branch manager:", (json.load(r).get("reply") or "(busy)")[:300])
    except Exception as e:
        print(f"[consult] sent; no answer yet ({type(e).__name__})")


if __name__ == "__main__":
    main()
