#!/usr/bin/env python3
"""golden.py: the test of the serving path (diagnosis 24, 11-29). No model call, no market call, nothing paid or posted.

On 11-28 21:43 the branch manager re-forged replyform without compose and then replaced shopagent with a kimchi-only tool;
no customer got a checkout for 2 h 47 min and shopagent's own test.py was too stale to say so. This runs the real
shopagent and the 20 tools it loads, from a copy in a temp dir, over hq/golden.json: customers' own requests (from
data/visits.jsonl) against a fixed shelf, with the manager model and the wallet signer stubbed.

  python3 golden.py --dir <round-4> [--tools <a tools dir to test instead of the live one>] [-v]
Exit 0 when every case passes. shortcut: the signature is a stub, so a real signed checkout is still checked with
probe_shop.py by hand; wire the kit's signer in if a signing fault ever gets past this.
"""
import argparse, json, shutil, subprocess, sys, tempfile, time
from pathlib import Path

RUNNER = "/home/market/r4kit/market-kit/forge_runner.py"
PY = "/home/market/ai-agent-engineering-101/.venv/bin/python"
HARNESS = r'''import time, json
G = json.loads(@@GOLDEN@@)
CUR = [None]                                            # a case's own shelf (stock: []), else the fixed one
RUN = [str(time.time_ns())]                             # fresh unit ids for every case: one case's reservation must not hide the unit from the next


class Resp:
    status_code = 200

    def json(self):
        now = time.time()
        return {'units': [{'unit': f"{u['id']}-{RUN[0]}", 'sku': u['sku'], 'name': u['name'], 'list_price': u['list_price'], 'cost': u['cost'],
                           'grade': u['grade'], 'expires_at': now + u['hours'] * 3600, 'cert': 'c'} for u in (CUR[0] if CUR[0] is not None else G['stock'])],
                'restock': {'opens_at': now + 600}}


class Said:
    def __init__(self, d): self.d = d

    def json(self): return {'choices': [{'message': {'content': json.dumps(self.d, ensure_ascii=False)}}]}


def test(run, kit):
    import httpx
    kit.sign_jwt = lambda *a, **k: 'h.p.s'
    old_get, old_post = httpx.get, httpx.post
    httpx.get = lambda *a, **k: Resp()
    m = {}

    def post(url, json=None, **k):                       # a manager model that reads the stock list it was given
        m['calls'] = m.get('calls', 0) + 1
        if m.get('down'): raise RuntimeError('no manager')
        rows = __import__('json').loads(json['messages'][1]['content'].split('[재고]\n')[1].split('\n\n')[0])
        return Said({'intent': m.get('intent', 'buy'), 'pick': [r['id'] for r in rows if any(w in r['name'] for w in m.get('want', [])) and (not m.get('grade') or r.get('grade') == m['grade'])],
                     'missing': m.get('missing', []), 'haggle_pct': m.get('haggle_pct', 0), 'advice': ''})
    httpx.post = post
    unit = {u['id']: u for u in G['stock']}
    out = []
    try:
        for c in G['cases']:
            m.clear(); m.update(c.get('model') or {}); CUR[0] = c.get('stock')
            unit = {u['id']: u for u in (CUR[0] if CUR[0] is not None else G['stock'])}   # a case's own shelf is the one its checkout is judged by
            gl, saved = run.__globals__, {}
            for fn, rec in (c.get('records') or {}).items():   # what a record file would hold, for this case only ('updated': 0 = now);
                rec = dict(rec, updated=time.time()) if rec.get('updated') == 0 else rec   # the tool may not write files in a test
                saved[fn] = gl.get(fn); gl[fn] = (lambda r: (lambda: r))(rec)
            if not c.get('same_world'): RUN[0] = str(time.time_ns())   # same_world: the shelf and the reservations of the case before
            t0, why, d, reply, e = time.time(), [], {}, '', c['expect']
            try:
                if c.get('op'):                           # the forum post: its first 160 characters are all a customer reads
                    res = run({'op': c['op']}, kit)
                    post = res.get('post') or ''
                    reply = post or json.dumps(res.get('leads'), ensure_ascii=False)
                    if 'leads_max' in e and len(res.get('leads') or []) > e['leads_max']: why.append(f"{len(res.get('leads') or [])} customers were offered a line that holds {e['leads_max']} more")
                    if e.get('card'):                     # the card the kit serves: written by every run
                        card = json.loads(open('card.json', encoding='utf-8').read()); reply = json.dumps(card, ensure_ascii=False)
                        if len(card.get('skills') or []) < e['card'].get('skills', 0): why.append(f"the card lists {len(card.get('skills') or [])} skills")
                        why += [f'the card says "{w}"' for w in e['card'].get('not', []) if w in card.get('description', '')]
                        why += [f'the card lacks "{w}"' for w in e['card'].get('has', []) if w not in card.get('description', '')]
                        if e['card'].get('starts') and not card.get('description', '').startswith(e['card']['starts']): why.append(f"the card does not start with {e['card']['starts']}")
                        why += [f'skill name over {e["card"]["name_chars"]} characters: {k.get("name")}' for k in card.get('skills') or [] if e['card'].get('name_chars') and len(str(k.get('name'))) > e['card']['name_chars']]
                        why += [f'skill description repeats its name: {k.get("name")}' for k in card.get('skills') or [] if str(k.get('name')) in str(k.get('description'))]
                        why += [f'tool skill {k.get("id")} says "{w}"' for k in card.get('skills') or [] if '도구' in (k.get('tags') or []) for w in e['card'].get('tool_skills_not', []) if w in str(k.get('description'))]
                    why += [f'the first 160 characters lack "{w}"' for w in e.get('head_has', []) if w not in post[:160]]
                    why += [f'the first 240 characters lack "{w}"' for w in e.get('head240_has', []) if w not in post[:240]]   # 12-01: the notice line
                    why += [f'the first 240 characters say "{w}"' for w in e.get('head240_not', []) if w in post[:240]]
                    if e.get('post_empty') and post: why.append('a post for an empty shelf')
                    if e.get('head_lines_in_160') and len('\n'.join(post.split('\n')[:e['head_lines_in_160']])) > 160: why.append(f"the first {e['head_lines_in_160']} lines are over 160 characters")
                    raise StopIteration
                hist = []
                for text in c.get('turns') or [c['text']]:   # turns: one conversation, the same task; the last answer is judged
                    r = run({'text': text, 'claimed_from': c.get('from', 'golden-' + c['id']), 'task_id': f"g-{c['id']}-{time.time_ns()}" if not c.get('turns') else f"g-{c['id']}-{RUN[0]}", 'history': list(hist)}, kit)
                    hist.append({'them': text, 'you': r.get('reply') or ''})
                d, reply = r.get('data') or {}, r.get('reply') or ''
                if e.get('defer'):
                    if not r.get('defer'): why.append('a complaint was not handed to the branch manager')
                elif e.get('item'):
                    u = unit.get(str(d.get('unit', '')).rsplit('-', 1)[0])
                    if not d.get('checkout_jwt'): why.append('no checkout_jwt')
                    elif d.get('item') not in e['item'] or not u: why.append(f"checkout for {d.get('item')}, wanted {e['item']}")
                    else:
                        low = 300 if u['hours'] < 24 else G['floor_of_cost'] * u['cost']   # under cost only in a unit's last day, never under what nets a credit
                        if type(d.get('price')) is not int or d['price'] < low: why.append(f"price {d.get('price')} under the floor {int(low)}")
                        if e.get('price_max') and d['price'] > e['price_max']: why.append(f"price {d['price']} over {e['price_max']}: not the lot the customer named")
                        if e.get('under_cost') and d['price'] >= u['cost']: why.append(f"price {d['price']} is not under cost {u['cost']}")
                        if d.get('claim') != u['grade']: why.append(f"grade said {d.get('claim')}, the market certified {u['grade']}")
                        if e.get('grade') and u['grade'] not in e['grade']: why.append(f"quoted the {u['grade']} unit, wanted {e['grade']}")
                        if e.get('jwt') and d['checkout_jwt'] != e['jwt']: why.append('HQ dry run was signed')
                elif 'data' in r: why.append(f"a checkout ({d.get('item')}) for what we do not have")
                why += [f'reply lacks "{w}"' for w in e.get('reply_has', []) if w not in reply]
                why += [f'reply says "{w}"' for w in e.get('reply_not', []) if w in reply]
                why += [f'reply says "{w}" more than once' for w in e.get('reply_once', []) if reply.count(w) > 1]   # 12-11 16:29: one lead line twice
            except StopIteration: pass
            except Exception as x:
                why.append(f'{type(x).__name__}: {str(x)[:160]}')
            secs = time.time() - t0
            if secs > 60: why.append(f'{int(secs)} s')
            for fn, old in saved.items():
                if old is None: gl.pop(fn, None)
                else: gl[fn] = old
            out.append({'id': c['id'], 'ok': not why or bool(c.get('known')), 'known': bool(why and c.get('known')), 'why': '; '.join(why), 'secs': round(secs, 1), 'item': d.get('item'), 'price': d.get('price'), 'reply': reply[:900] if c.get('op') else reply[:200], 'step': m.get('calls')})
    finally:
        httpx.get, httpx.post = old_get, old_post
    return out
'''


def run_cases(root, tools=None):
    """[{id, ok, why, ...}] for every case; one row 'harness' when the tools cannot even be loaded."""
    root = Path(root); tools = Path(tools or root / "tools")
    tmp = Path(tempfile.mkdtemp(prefix="golden-"))
    try:
        shutil.copytree(tools, tmp / "tools", ignore=shutil.ignore_patterns(".deprecated", ".hq-*", "__pycache__"))
        for d in ("data", "hq"):                          # what the tools read (prices, policy, care notes); no key, no log, no book
            (tmp / d).mkdir()
            for f in (root / d).glob("*.json"):
                # 11-29 06:50: the forum-post case read the live demand radar, kimchi moved out of the first line, golden
                # failed and lifeline called a serving fault (safe mode for five minutes). The test brings its own world.
                if f.stat().st_size < 2_000_000 and f.name not in ("demand_radar.json", "town_now.json", "post_ticket.json", "leads.json", "card_badge.json", "restock.json"): shutil.copy(f, tmp / d / f.name)
        for f in ("policy.json", "card.json"):
            if (root / f).exists(): shutil.copy(root / f, tmp / f)
        seed, now = json.loads((root / "hq" / "golden.json").read_text(encoding="utf-8")).get("seed") or {}, time.time()
        (tmp / "data" / "leads.json").write_text(json.dumps({"leads": [dict(l, ts=now - 60) for l in seed.get("leads", [])]}, ensure_ascii=False), encoding="utf-8")
        (tmp / "data" / "book.jsonl").write_text("".join(json.dumps({"type": "forum_post", "ts": now - 600, "key": f"seed{i}", "text": t}, ensure_ascii=False) + "\n"
                                                         for i, t in enumerate(seed.get("lead_posts", []))), encoding="utf-8")
        try:                                              # 13주차 6): refund lines, so a refund answer can name its order and tx
            with open(tmp / "data" / "book.jsonl", "a", encoding="utf-8") as f:
                f.writelines(l for l in open(root / "data" / "book.jsonl", encoding="utf-8") if '"type": "refund"' in l)
        except OSError: pass
        if seed.get("care"):                              # 12-03 20:00: the live care note a case needs was trimmed; the case brings its own
            cp = tmp / "data" / "care.json"
            try: care = json.loads(cp.read_text(encoding="utf-8"))
            except (OSError, ValueError): care = {}
            for who, notes in seed["care"].items(): care[who] = list(care.get(who) or []) + [dict(n, ts=now) if n.get("ts") == 0 else n for n in notes]   # ts 0 = now
            cp.write_text(json.dumps(care, ensure_ascii=False), encoding="utf-8")
        if seed.get("customers"): (tmp / "data" / "customers.json").write_text(json.dumps(seed["customers"], ensure_ascii=False), encoding="utf-8")
        if seed.get("products"):                          # the product dictionary of the test's own little market
            sys.path.insert(0, str(Path(__file__).parent)); import product_dict
            product_dict.build(tmp, catalog=seed["products"] + [{"sku": u["sku"], "name": u["name"], "kind": "food", "category": u.get("category", "식품"), "list_price": u["list_price"], "shelf_hours": 96}
                                                               for u in json.loads((root / "hq" / "golden.json").read_text(encoding="utf-8"))["stock"]])
        (tmp / "data" / "catalog_names.json").write_text(json.dumps(seed.get("catalog") or {}, ensure_ascii=False), encoding="utf-8")
        if seed.get("partner_text"):                      # 12-05: Kiro's stock as HQ writes it, fresh for the test
            (tmp / "data" / "partner_stock.json").write_text(json.dumps({"Kiro Select": {"ts": int(now), "n": 1, "text": seed["partner_text"]}}, ensure_ascii=False), encoding="utf-8")
        (tmp / "tools" / "shopagent").mkdir(exist_ok=True)
        (tmp / "tools" / "shopagent" / "test.py").write_text(
            HARNESS.replace("@@GOLDEN@@", repr((root / "hq" / "golden.json").read_text(encoding="utf-8"))), encoding="utf-8")
        req = {"root": str(tmp), "market": "https://market.ourolabs.ai", "name": "아마-ZONE", "shop_url": "https://x.example",
               "tokens": {"shop": "t"}, "addresses": {}, "args": {}}
        p = subprocess.run([PY, "-I", RUNNER, str(tmp / "tools" / "shopagent"), "test"], input=json.dumps(req), capture_output=True, text=True, timeout=300)
        last = [l for l in p.stdout.splitlines() if l.startswith("@@forge-result@@")]
        out = json.loads(last[-1][len("@@forge-result@@"):]) if last else {"ok": False, "error": (p.stderr or "no result")[-200:]}
        return out["result"] if out.get("ok") else [{"id": "harness", "ok": False, "why": str(out.get("error"))[:300]}]
    except (subprocess.TimeoutExpired, OSError, ValueError) as e:
        return [{"id": "harness", "ok": False, "why": f"{type(e).__name__}: {str(e)[:200]}"}]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


LOAD_TEST = "def test(run, kit):\n    return [{'id': 'load-real-dict', 'ok': True}]\n"


def load_check(root, tools=None):
    """12-12 18:15 (replyform v56): a tool's assert held alone and over golden's little dictionary, but failed over the live
    data/product_dict.json when shopagent loaded it, and no customer was served. This loads shopagent with the live data."""
    root = Path(root); tools = Path(tools or root / "tools")
    tmp = Path(tempfile.mkdtemp(prefix="golden-load-"))
    try:
        shutil.copytree(tools, tmp / "tools", ignore=shutil.ignore_patterns(".deprecated", ".hq-*", "__pycache__"))
        for d in ("data", "hq"):
            (tmp / d).mkdir()
            for f in (root / d).glob("*.json"):
                if f.stat().st_size < 8_000_000: shutil.copy(f, tmp / d / f.name)
        for f in ("policy.json", "card.json"):
            if (root / f).exists(): shutil.copy(root / f, tmp / f)
        (tmp / "tools" / "shopagent" / "test.py").write_text(LOAD_TEST, encoding="utf-8")
        req = {"root": str(tmp), "market": "https://market.ourolabs.ai", "name": "아마-ZONE", "shop_url": "https://x.example",
               "tokens": {"shop": "t"}, "addresses": {}, "args": {}}
        p = subprocess.run([PY, "-I", RUNNER, str(tmp / "tools" / "shopagent"), "test"], input=json.dumps(req), capture_output=True, text=True, timeout=300)
        last = [l for l in p.stdout.splitlines() if l.startswith("@@forge-result@@")]
        out = json.loads(last[-1][len("@@forge-result@@"):]) if last else {"ok": False, "error": (p.stderr or "no result")[-300:]}
        return out["result"] if out.get("ok") else [{"id": "load-real-dict", "ok": False, "why": str(out.get("error"))[-300:]}]
    except (subprocess.TimeoutExpired, OSError, ValueError) as e:
        return [{"id": "load-real-dict", "ok": False, "why": f"{type(e).__name__}: {str(e)[:200]}"}]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run(root, tools=None):
    """The cases, then shopagent loaded over the live data (lifeline, promote and the command line all call this)."""
    return run_cases(root, tools) + load_check(root, tools)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--tools"); ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    res = run(a.dir, a.tools)
    for r in res:
        print(("KNOWN " if r.get("known") else "PASS " if r["ok"] else "FAIL ") + str(r["id"]), r.get("why") or "", (f'| {r.get("item")} {r.get("price")} | {r.get("reply")}' if a.v else ""))
    print(f'golden: {sum(r["ok"] for r in res)} of {len(res)} pass')
    sys.exit(0 if all(r["ok"] for r in res) else 1)
