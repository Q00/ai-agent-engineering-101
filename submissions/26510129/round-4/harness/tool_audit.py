#!/usr/bin/env python3
"""Tool audit for the Round 4 shop: the evaluator of the tool lifecycle (code, no LLM). Added 2026-12-08.

    python3 harness/tool_audit.py          # writes harness/out/tool_audit.json and tool_audit.md, prints the summary

Roles (research/self-managing-tool-agent.md, section 3):
  evaluator  this file. Reads what the kit already records (tools/*/permission.yml and forge.json, tools/index.json,
             logs/react.jsonl, logs/forge.jsonl) and the owner's rules (harness/tool_policy.json), scores every tool
             and writes tickets. It never touches tools/ or the agent.
  manager    the agent itself. Its forged tool `tool_maintenance` lists the open tickets from tool_audit.json and records
             each decision in tool_lifecycle.jsonl; the change itself is the agent's own forge_tool, so every new
             version has a forge record and the old code stays in tools/.deprecated/.
  gate       harness/tool_policy.json: which tools are never retired, which changes wait for the owner.

Tickets (id = kind:tool@version, so a new version gets a fresh ticket):
  retire    unused for retire_idle_hours, not in keep or owner_approval. Carries the exact stub to forge: same name,
            no permissions, returns {"retired": true, ...}. Retiring a tool that holds wallet permission comes first.
  repair    repair_min_errors failed calls with the same error within repair_window_hours.
  repair    also on the first failure of a version still in probation (fix forward), unless the tool is the owner's.
  rollback  a version forged within probation_hours that failed rollback_min_errors times since. Always the owner's.
  revive    a retired tool the agent called twice since retiring it. Always the owner's.
"""
import collections, datetime, json, os, re, time

R4 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(R4, "harness", "out")
TOOLS = os.path.join(R4, "tools")


def jl(path):
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except FileNotFoundError:
        return


def perm_of(text):
    """The few keys we need from permission.yml (the kit writes a fixed, simple layout)."""
    out = {"permission": {}}
    for line in text.splitlines():
        key, _, val = line.strip().partition(":")
        val = val.strip()
        if line.startswith("  "):
            out["permission"][key] = val
        elif key in ("name", "description", "version"):
            out[key] = val
    return out


def error_kind(err):
    err = str(err or "")
    if "timed out" in err:
        return "timed out"
    return re.sub(r"\d+", "N", err.split(":")[0])[:60] or "error"


def audit(now=None):
    now = now or time.time()
    pol = json.load(open(os.path.join(R4, "harness", "tool_policy.json"), encoding="utf-8"))
    keep, gated = set(pol["keep"]["tools"]), set(pol["owner_approval"]["tools"])
    stats = json.load(open(os.path.join(TOOLS, "index.json"), encoding="utf-8"))

    tools = {}
    for name in sorted(os.listdir(TOOLS)):
        d = os.path.join(TOOLS, name)
        if name.startswith(".") or not os.path.isdir(d) or not os.path.exists(os.path.join(d, "forge.json")):
            continue
        p = perm_of(open(os.path.join(d, "permission.yml"), encoding="utf-8").read())
        fj = json.load(open(os.path.join(d, "forge.json"), encoding="utf-8"))
        s = stats.get(name, {})
        tools[name] = {
            "tool": name, "version": int(p.get("version") or fj.get("version") or 1), "forged_at": fj.get("forged_at", 0),
            "description": p.get("description", ""), "retired": p.get("description", "").startswith("RETIRED"),
            "wallet": p["permission"].get("wallet", ""), "pay_limit": p["permission"].get("pay_limit", ""),
            "handles": p["permission"].get("handles", ""), "uses": s.get("uses", 0), "fails": s.get("fails", 0),
            "last": s.get("last", 0), "chars": os.path.getsize(os.path.join(d, "logic.py")),
            "old_versions": sorted(int(x.split("@")[1]) for x in os.listdir(os.path.join(TOOLS, ".deprecated"))
                                   if x.startswith(name + "@")) if os.path.isdir(os.path.join(TOOLS, ".deprecated")) else [],
        }

    # Calls and errors per tool from the agent's own trajectory (the kit logs every move with its observation).
    since = now - max(pol["repair_window_hours"], 72) * 3600
    calls = collections.defaultdict(list)                 # tool -> [(ts, ok, error)]
    for e in jl(os.path.join(R4, "logs", "react.jsonl")):
        t, a = e.get("ts", 0), e.get("action")
        if t < since or a not in tools:
            continue
        obs = str(e.get("observation") or "")
        ok = not obs.startswith('{"ok": false')
        err = None
        if not ok:
            m = re.search(r'"error": "((?:[^"\\]|\\.)*)"', obs)
            err = m.group(1) if m else obs[:120]
        elif '"errors": [{' in obs and _top_errors(obs):
            # 12-12 23:4x: a call that returns ok with an errors list inside (window_buyer: payment sent but its
            # confirmation failed) is a partial failure. These were counted as successes, so window_buyer showed
            # 1 failure in 2,505 calls while 8 such calls happened 11-30..12-12 (one cost a double payment on 12-08).
            m = re.search(r'"error": "((?:[^"\\]|\\.)*)"', obs.split('"errors": [', 1)[1])
            ok, err = False, "partial: " + (m.group(1)[:60] if m else "errors in result")
        calls[a].append((t, ok, err))
    # The a2a handler is called by the kit for each customer message, not by the mind: its calls are in talk.jsonl
    # ("by": "tool" = the handler answered, "mind" = it deferred or failed and the mind answered).
    handler = next((n for n, t in tools.items() if "a2a" in t["handles"]), None)
    if handler:
        for e in jl(os.path.join(R4, "logs", "talk.jsonl")):
            if e.get("ts", 0) >= since:
                calls[handler].append((e["ts"], True, None) if e.get("by") == "tool" else (e["ts"], True, "deferred"))
    forges = collections.defaultdict(list)
    for e in jl(os.path.join(R4, "logs", "forge.jsonl")):
        if e.get("ts", 0) >= since:
            forges[e.get("tool")].append(e)
    decisions = {}
    for e in jl(os.path.join(R4, "tool_lifecycle.jsonl")):
        decisions[e.get("ticket")] = e

    tickets = []
    for name, t in tools.items():
        c = calls.get(name, [])
        t["calls_24h"] = sum(1 for x in c if x[0] >= now - 86400)
        t["fails_24h"] = sum(1 for x in c if x[0] >= now - 86400 and not x[1])
        if name == handler:
            t["deferred_24h"] = sum(1 for x in c if x[0] >= now - 86400 and x[2] == "deferred")
        t["idle_hours"] = round((now - t["last"]) / 3600, 1) if t["last"] else None
        t["forge_fails_72h"] = sum(1 for f in forges.get(name, []) if not f.get("passed"))
        errs = [x for x in c if not x[1]]
        t["last_error"] = errs[-1][2][:160] if errs else None
        vid = f"{name}@{t['version']}"
        since_forge = [x for x in c if x[0] >= t["forged_at"]]
        t["probation"] = t["version"] > 1 and now - t["forged_at"] < pol["probation_hours"] * 3600 and not t["retired"]

        if t["retired"]:
            prev = t["old_versions"][-1] if t["old_versions"] else t["version"] - 1
            rid = f"retire:{name}@{prev}"
            if rid not in decisions and now - t["forged_at"] < 86400:
                tickets.append({"id": rid, "kind": "retire", "tool": name, "owner_approval": False,
                                "status": "already retired: do not forge again, only record the decision",
                                "reason": f"v{t['version']}로 이미 은퇴했지만 결정 기록이 없다"})
            back = [x for x in since_forge]
            if len(back) >= 2:
                tickets.append({"id": f"revive:{vid}", "kind": "revive", "tool": name, "owner_approval": True,
                                "reason": f"은퇴한 뒤에도 {len(back)}번 호출됨: 아직 필요한 도구일 수 있다"})
            continue
        if t["probation"]:
            bad = [x for x in since_forge if not x[1]]
            if bad and name not in gated:            # fix forward first: the agent may repair its own new version
                k1 = error_kind(bad[-1][2])
                tickets.append({"id": f"repair:{vid}", "kind": "repair", "tool": name, "owner_approval": False,
                                "reason": f"v{t['version']}을 만든 뒤 {len(since_forge)}번 중 {len(bad)}번 실패 ({k1})",
                                "errors": [{"at": time.strftime("%m-%d %H:%M", time.localtime(x[0])), "error": x[2][:200]}
                                           for x in bad[-3:]],
                                "hint": pol["repair_hints"].get(k1, pol["repair_hints"]["default"])})
            if len(bad) >= pol["rollback_min_errors"]:
                tickets.append({"id": f"rollback:{vid}", "kind": "rollback", "tool": name, "owner_approval": True,
                                "reason": f"v{t['version']}을 만든 뒤 {len(since_forge)}번 중 {len(bad)}번 실패: "
                                          f"{bad[-1][2][:120]}",
                                "previous": f"tools/.deprecated/{name}@{t['old_versions'][-1]}" if t["old_versions"] else None})
        kinds = collections.Counter(error_kind(x[2]) for x in errs
                                    if x[0] >= now - pol["repair_window_hours"] * 3600 and x[0] >= t["forged_at"])
        if kinds and not t["probation"]:
            kind, n = kinds.most_common(1)[0]
            if n >= pol["repair_min_errors"]:
                samples = [{"at": time.strftime("%m-%d %H:%M", time.localtime(x[0])), "error": x[2][:160]}
                           for x in errs if error_kind(x[2]) == kind][-3:]
                tickets.append({"id": f"repair:{vid}", "kind": "repair", "tool": name, "owner_approval": name in gated,
                                "reason": f"{pol['repair_window_hours']}시간 동안 같은 오류 {n}번 ({kind})",
                                "errors": samples, "calls_72h": len(c),
                                "hint": pol["repair_hints"].get(kind, pol["repair_hints"]["default"])})
        if (name not in keep and name not in gated and t["idle_hours"] is not None
                and t["idle_hours"] >= pol["retire_idle_hours"] and not t["handles"]):
            use = pol["replaced_by"].get(name)
            today = datetime.date.fromtimestamp(now).isoformat()
            money = f" 지갑 권한({t['wallet']}, 한도 {t['pay_limit']})이 있어 쓰지 않는 채로 두면 위험하다." if t["wallet"] else ""
            reason = (f"마지막 사용 {t['idle_hours']:.0f}시간 전, 모두 {t['uses']}번 쓰임."
                      + (f" {use}가 같은 일을 한다." if use else "") + money)
            stub = {
                "name": name,
                "description": f"RETIRED {today}. " + (f"대신 {use}. " if use else "") + "쓰지 말 것.",
                "logic": f"def run(args,kit):\n return {{'retired':True,'tool':'{name}','since':'{today}','use':{use!r}}}\n",
                "test": "def test(run,kit):\n assert run({},kit)['retired'] is True\n",
                "permission": {},
            }
            tickets.append({"id": f"retire:{vid}", "kind": "retire", "tool": name, "owner_approval": False,
                            "reason": reason, "wallet": bool(t["wallet"]), "idle_hours": t["idle_hours"], "stub": stub})

    order = {"rollback": 0, "repair": 1, "revive": 2, "retire": 3}
    tickets.sort(key=lambda k: (order[k["kind"]], not k.get("wallet"), -(k.get("idle_hours") or 0)))
    for k in tickets:
        d = decisions.get(k["id"])
        k["decision"] = d.get("decision") if d else None
        if d and d.get("decision") == "retired" and not tools[k["tool"]]["retired"]:
            k["mismatch"] = "decision says retired but the tool's current version is not the retired stub"
    recent = []
    for f in jl(os.path.join(R4, "logs", "forge.jsonl")):
        if f.get("ts", 0) >= now - 6 * 3600:
            rec = next((d for d in decisions.values() if d.get("tool") == f.get("tool")
                        and 0 <= d.get("ts", 0) - f["ts"] <= 600), None)
            recent.append({"at": time.strftime("%H:%M", time.localtime(f["ts"])), "tool": f.get("tool"),
                           "version": f.get("version"), "passed": f.get("passed"),
                           "ticket": rec.get("ticket") if rec else None})
    # 12-12: what the core tools achieve, not only whether they crash (report only, never a ticket):
    # window_buyer declines by reason, and customers who say the checkout signature did not verify.
    declines = collections.Counter()
    for e in jl(os.path.join(R4, "logs", "react.jsonl")):
        if e.get("action") == "window_buyer" and e.get("ts", 0) >= now - 86400:
            try:
                for u in json.loads(e.get("observation") or "")["result"].get("declined", []):
                    declines[u.get("why")] += 1
            except (ValueError, KeyError, TypeError, AttributeError):
                pass
    sig = re.compile(r"서명[이가]?\s*(확인되지|확인이 안|확인 안|검증되지|맞지 않|일치하지)|결제가 거절|거절됐")
    complaints = sum(1 for e in jl(os.path.join(R4, "logs", "talk.jsonl"))
                     if e.get("ts", 0) >= now - 86400 and sig.search(str(e.get("text") or "")))
    effect = {"declines": dict(declines.most_common(5)), "signature_complaints": complaints}
    try:
        partial_checks = check_partials(now)
    except Exception as e:                    # the network or the cache may fail; the audit itself must not
        partial_checks = [{"verdict": "error", "note": f"{type(e).__name__}: {str(e)[:120]}"}]
    return {"generated": int(now), "recent_forges": recent, "generated_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
            "effect": effect, "partial_checks": partial_checks,
            "policy": {k: pol[k] for k in pol if k.endswith(("hours", "errors", "list"))},
            "tools": list(tools.values()), "tickets": tickets,
            "lifecycle": list(decisions.values())[-20:]}


SUP = os.path.join(R4, "harness", "out", "supply_cache.json")


def _our_supplies(now):
    """Our supply rows of the last 48 h from the public ledger, kept in a small incremental cache (the harness's full
    ledger cache is ~100 MB). Each row carries the tx_hash of the payment that bought it."""
    import urllib.request
    st = read_json(SUP)
    if not st:
        big = os.path.expanduser("~/Desktop/han/agent-market/harness-cache/ledger.json")
        L = json.load(open(big))
        st = {"seq": L[-1]["seq"], "rows": [r for r in L if r.get("kind") == "supply"
                                             and (r.get("data") or {}).get("shop") == "jiseokkk" and r["ts"] > now - 48 * 3600]}
    for _ in range(20):
        page = json.load(urllib.request.urlopen(urllib.request.Request(
            f"https://market.ourolabs.ai/api/ledger?after={st['seq']}", headers={"user-agent": "market-study/1.0"}), timeout=60))
        if not page:
            break
        st["seq"] = page[-1]["seq"]
        st["rows"] += [r for r in page if r.get("kind") == "supply" and (r.get("data") or {}).get("shop") == "jiseokkk"]
        if len(page) < 500:
            break
    st["rows"] = [r for r in st["rows"] if r["ts"] > now - 48 * 3600]
    json.dump(st, open(SUP, "w"))
    return st["rows"]


def read_json(p):
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        return None


def check_partials(now):
    """12-14 (the person: "도구 확인해", then "이렇게 도구 이상 감지하는거 알려주는 거 보고서에 커밋될 수 있도록"):
    every window_buyer call of the last 24 h that returned a payment-confirmation error is checked against money
    and stock. Payments come from logs/agent-kit.log ("[maroo] window_buyer sent X tOKRW ... /tx/<hash>") around that
    call; deliveries from the public ledger (our supply rows, each with the paying tx_hash). A payment without a
    delivery is money that left without stock (the 12-08 double payment). Checks younger than 10 min wait."""
    calls = []
    for e in jl(os.path.join(R4, "logs", "react.jsonl")):
        if e.get("action") != "window_buyer" or e.get("ts", 0) < now - 86400:
            continue
        try:
            r = json.loads(e.get("observation") or "")["result"]
        except (ValueError, KeyError, TypeError):
            continue
        if isinstance(r, dict) and r.get("errors"):
            calls.append((e["ts"], r))
    if not calls:
        return []
    supplies = _our_supplies(now)
    paid_tx = {str((r.get("data") or {}).get("tx_hash") or "").lower(): r for r in supplies}
    log = open(os.path.join(R4, "logs", "agent-kit.log"), encoding="utf-8", errors="replace").read().splitlines()[-60000:]
    out = []
    for ts, r in calls:
        if now - ts < 600:
            continue
        hhmmss = time.strftime("%H:%M:%S", time.localtime(ts))
        idx = max((i for i, l in enumerate(log) if l.startswith(hhmmss + " [mind] window_buyer")), default=None)
        names = ", ".join(sorted({str(x.get("sku")) for x in r["errors"]}))
        row = {"at": time.strftime("%m-%d %H:%M", time.localtime(ts)), "skus": names, "error": str(r["errors"][0].get("error"))[:90]}
        if idx is None:
            row.update(verdict="unknown", note="이 매입 호출을 에이전트 로그에서 찾지 못함")
            out.append(row)
            continue
        pays = []
        for l in log[max(0, idx - 40):idx + 60]:
            m = re.match(r"(\d\d:\d\d:\d\d) \[maroo\] window_buyer sent ([0-9.]+) tOKRW .*?/tx/(0x[0-9a-fA-F]+)", l)
            if m:
                pays.append({"at": m.group(1), "credits": round(float(m.group(2)) * 1000), "tx": m.group(3).lower()})
        missing = [p for p in pays if p["tx"] not in paid_tx]
        row.update(payments=len(pays), delivered=len(pays) - len(missing),
                   missing=[{"at": p["at"], "credits": p["credits"], "tx": p["tx"][:14]} for p in missing],
                   verdict="ok" if not missing else "paid_no_stock")
        out.append(row)
    return out


def _top_errors(obs):
    """True when the tool's own result carries a non-empty errors list (not text quoted inside it, like the
    maintenance list that repeats another tool's error)."""
    try:
        r = json.loads(obs).get("result")
        return isinstance(r, dict) and isinstance(r.get("errors"), list) and bool(r["errors"])
    except (ValueError, AttributeError):
        return False


def markdown(a):
    tools, tickets = a["tools"], a["tickets"]
    live = [t for t in tools if not t["retired"]]
    open_ = [k for k in tickets if not k["decision"]]
    lines = [f"## 도구 감사 ({a['generated_at']})",
             f"- 도구 {len(tools)}개: 사용 중 {len(live)}, 은퇴 {len(tools) - len(live)}; 최근 24시간에 쓰인 도구 "
             f"{sum(1 for t in tools if t['calls_24h'])}개",
             f"- 요청서 {len(tickets)}건: 미처리 {len(open_)} (사장 승인 필요 {sum(1 for k in open_ if k['owner_approval'])}), "
             f"처리됨 {len(tickets) - len(open_)}"]
    for k in tickets:
        lines.append(f"  - [{k['decision'] or '미처리'}] {k['kind']} {k['tool']}"
                     + (" (사장 승인)" if k["owner_approval"] else "") + f": {k['reason'][:110]}"
                     + (f" ⚠ {k['mismatch']}" if k.get("mismatch") else ""))
    probation = [t for t in tools if t["probation"]]
    for t in probation:
        lines.append(f"- 관찰 중: {t['tool']} v{t['version']} (만든 지 {(a['generated'] - t['forged_at']) / 3600:.1f}시간, "
                     f"24시간 호출 {t['calls_24h']} / 실패 {t['fails_24h']})")
    core = [t for t in tools if t["calls_24h"] >= 20]
    lines.append("- 많이 쓰는 도구 24시간: " + ", ".join(f"{t['tool']} v{t['version']} {t['calls_24h']}회/실패 {t['fails_24h']}"
                                                  for t in sorted(core, key=lambda t: -t["calls_24h"])))
    for t in tools:                       # 12-12: partial failures are listed apart so they are not mistaken for crashes
        if t.get("last_error", "") and str(t.get("last_error")).startswith("partial:"):
            lines.append(f"- 부분 실패: {t['tool']} v{t['version']} 24시간 {t['fails_24h']}건, 마지막: {t['last_error'][:90]}")
    for c in a.get("partial_checks") or []:   # 12-14: every payment-confirmation error checked against money and stock
        if c.get("verdict") == "ok":
            lines.append(f"- 결제 확인 실패 검증 {c['at']} ({c['skus']}): 그 호출의 송금 {c['payments']}건이 모두 장부에 입고됨 → 이중 결제·손실 없음")
        elif c.get("verdict") == "paid_no_stock":
            lines.append(f"- ⚠ 결제 확인 실패 검증 {c['at']} ({c['skus']}): 송금 {c['payments']}건 중 {len(c['missing'])}건이 입고 없음 "
                         + ", ".join(f"{m['at']} {m['credits']:,}원 {m['tx']}" for m in c["missing"]) + " → 이중 결제 의심, 환불·조사 필요")
        else:
            lines.append(f"- 결제 확인 실패 검증 {c.get('at', '')}: 판정 못 함 ({c.get('note', '')})")
    eff = a.get("effect") or {}
    if eff:
        lines.append("- 효과(24시간): 매입 거절 사유 " + ", ".join(f"{k} {v}" for k, v in eff.get("declines", {}).items())
                     + f"; 손님 서명 실패 신고 {eff.get('signature_complaints', 0)}건")
    for f in a.get("recent_forges", []):
        lines.append(f"- forge {f['at']} {f['tool']} v{f['version']} {'통과' if f['passed'] else '시험 실패'}"
                     + (f" (요청서 {f['ticket']})" if f.get("ticket") else " (요청서 없이 스스로)"))
    for e in a["lifecycle"][-5:]:
        lines.append(f"- 기록 {time.strftime('%m-%d %H:%M', time.localtime(e.get('ts', 0)))} {e.get('ticket')}: "
                     f"{e.get('decision')} {str(e.get('note') or '')[:80]}")
    return "\n".join(lines) + "\n"


def main(quiet=False):
    a = audit()
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(OUT, "tool_audit.json.tmp")
    json.dump(a, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(OUT, "tool_audit.json"))
    md = markdown(a)
    open(os.path.join(OUT, "tool_audit.md"), "w", encoding="utf-8").write(md)
    if not quiet:
        print(md)
    return a


if __name__ == "__main__":
    main()
