#!/usr/bin/env python3
"""Layer 2 measurement for lee-sungsoo: prints one JSON object with what the meta-harness needs to diagnose.
Read-only. Run: python3 ~/r4-v1/meta/measure.py [hours=3]

'efficiency' is the list of harness efficiency metrics (how the shop's loop and the meta loop spend their effort,
next to the rank and sales numbers). Every metric carries its n and its period."""
import collections, json, os, re, statistics, sys, time
import urllib.request

HOME = os.path.expanduser('~/r4-v1'); AG = HOME + '/agent'; MD = HOME + '/meta'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'agent'))
import toolsource
H = float(sys.argv[1]) if len(sys.argv) > 1 else 3; now = time.time(); since = now - H * 3600


def rd(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def jl(p, n=5000):
    try:
        out = []
        for l in open(p).readlines()[-n:]:
            try:
                out.append(json.loads(l))
            except Exception:
                pass
        return out
    except Exception:
        return []


def market_channels(now, since, steps, demand, book, units, stock_prices, mentions, card, card_mtime):
    posts = set()
    for step in steps:
        if step.get('action') != 'forum_post':
            continue
        try:
            observation = json.loads(step.get('observation') or '{}')
            result = observation.get('result') or {}
            if observation.get('ok') and result.get('status') == 200 and type(result.get('post')) is int:
                posts.add(result['post'])
        except (TypeError, ValueError):
            continue
    likes, dislikes = forum_votes(posts)
    items = None if mentions is None else {x['id']: x.get('kind') for x in mentions.get('items', [])
                                           if x.get('ts') is not None and since <= x['ts'] <= now}
    kinds = collections.Counter((items or {}).values())
    card_products = (card or {}).get('products', [])
    clearance = {(u.get('sku'), u.get('grade')) for u in units
                 if stock_prices.get(u.get('unit'), {}).get('rule') == 'clearG2'}
    description = str((card or {}).get('description', ''))
    featured = description.partition('정리 특가: ')[2].partition(' (오래 진열된 생활용품')[0]
    promoted = sum(f"{p['name']} {p['grade']}등급 {p['price']}원" in featured for p in card_products)
    card_clearance = promoted if featured else sum((p.get('sku'), p.get('grade')) in clearance for p in card_products)

    # Book timestamps are when the inventory sync observed a sale. Omit expired units and deduplicate unit IDs.
    removed = {}
    for row in book:
        expired = {u.get('unit') for u in row.get('expired') or []}
        for unit in row.get('sold') or []:
            key = unit.get('unit')
            if key and key not in expired and unit.get('kind') == 'goods':
                removed.setdefault(key, (unit, row.get('ts', 0)))
    goods = {u['unit']: (u, now + 1) for u in units if u.get('kind') == 'goods' and u.get('unit')}
    goods.update(removed)
    offers = []
    sales = 0
    for key, (unit, sold_at) in goods.items():
        supplied = ((unit.get('cert') or {}).get('cert') or {}).get('supplied_at')
        supplied = supplied or unit.get('received_at') or unit.get('supplied_at')
        if not supplied:
            continue
        eligible_at = float(supplied) + 2 * 86400
        if eligible_at > min(sold_at, now) or sold_at < since:
            continue
        label = unit.get('name') or ''
        terms = set(re.findall('[가-힣]{2,}', label)) - STOPW - {'상품', '세트', '전용', '가정용'}
        offers.append((eligible_at, sold_at, unit.get('sku'), terms, sizes(label)))
        sales += key in removed and since <= sold_at <= now

    inquiries = 0
    for ask in demand:
        ts, message = ask.get('ts', 0), str(ask.get('text') or '')
        if not since <= ts <= now:
            continue
        message_sizes = sizes(message)
        match = any(eligible <= ts <= sold and (sku and sku in message or
                    any(term in message for term in terms) and
                    (not message_sizes or not product_sizes or message_sizes & product_sizes))
                    for eligible, sold, sku, terms, product_sizes in offers)
        inquiries += match or bool(re.search(r'정리\s*특가|처분\s*품', message) and
                                   any(eligible <= ts <= sold for eligible, sold, *_ in offers))

    return {'posts': len(posts), 'likes': likes, 'dislikes': dislikes,
            'mentions': len(items) if items is not None else None,
            'praise': kinds['praise'] if items is not None else None,
            'problems': kinds['refund'] + kinds['issue'] if items is not None else None,
            'questions': kinds['question'] if items is not None else None,
            'card_age_min': round(max(0, now - card_mtime) / 60) if card_mtime is not None else None,
            'card_clearance': card_clearance if card is not None else None,
            'card_featured': promoted if card is not None else None,
            'clearance_inquiries': inquiries, 'clearance_sales': sales}


def forum_votes(posts):
    """Current votes for successfully logged posts. An unavailable ID makes the total unknown."""
    likes, dislikes = 0, 0
    deadline = time.monotonic() + 20
    for pid in sorted(posts):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None, None
        try:
            url = f'https://market.ourolabs.ai/api/forum?since={pid - 1}&limit=1'
            with urllib.request.urlopen(url, timeout=min(4, remaining)) as response:
                rows = json.load(response)
            row = rows[0]
            if (row['id'], row['role'], row['author'].lower()) != (pid, 'shop', 'lee-sungsoo'):
                return None, None
            likes += int(row['likes'])
            dislikes += int(row['dislikes'])
        except (IndexError, KeyError, OSError, TypeError, ValueError):
            return None, None
    return likes, dislikes


def hm(t):
    return time.strftime('%H:%M', time.localtime(t))


def dhm(t):
    return time.strftime('%m-%d %H:%M', time.localtime(t))


def pc(a, b):
    return round(100 * a / b, 1) if b else None


def code_blocks(goal):
    """Verbatim tool code in the goal, the same blocks meta/agent/limits.py reads: {tool: chars of logic + test}."""
    out = {}
    for m in re.finditer(r'\[([a-z_]+) logic\.py[^\]\n]*\]', goal):
        t = re.search(r'\[%s test\.py[^\]\n]*\]' % m.group(1), goal[m.end():])
        if not t:
            continue
        body = goal[m.end():m.end() + t.start()]
        rest = goal[m.end() + t.end():]
        rest = rest[rest.find('\n') + 1:] if '\n' in rest else ''
        test = []
        for line in rest.split('\n'):
            if not line.strip() or re.match(r'\d+\) [a-z_]+|\[', line):
                break
            test.append(line)
        out[m.group(1)] = len(body[body.find('\n') + 1:] if '\n' in body else '') + len('\n'.join(test))
    return out


def fixed_order(goal, names):
    """The per-run paragraph of the goal -> (its text, the tool order written with arrows, {tool: tools the goal
    lets follow it again}). 'restock(창이 열려 있으면 산 뒤 inventory_sync 다시)' gives {'restock': {'inventory_sync'}}."""
    m = re.search(r'\[매 실행\][^\n]*', goal)
    para = m.group(0) if m else ''
    chain, opt = [], {}
    start = re.search(r'[a-z_]+(?:\([^)]*\))?\s*→', para)  # the first 'tool →': with the plan gate (v1.50) other words stand between '그다음' and the order
    for seg in para[start.start():].split('→') if start else []:
        h = re.match(r'\s*([a-z_]+)(\([^)]*\))?', seg)
        if h:
            chain.append(h.group(1))
            opt[h.group(1)] = {w for w in re.findall(r'[a-z_]+', h.group(2) or '') if w in names}
    return para, chain, opt


def order_kinds(acts, chain, opt):
    """How one run's calls differ from the goal's fixed order: a set of 'skipped', 'repeated', 'reordered' (empty:
    the same order). Calls to tools outside the order are ignored here (they are counted as off-list calls), and
    a follow-up call the goal itself allows is not a repeat."""
    seq = []
    for a in acts:
        if a in chain and not (seq and a in opt.get(seq[-1], ())):
            seq.append(a)
    kinds = set()
    if set(chain) - set(seq):
        kinds.add('skipped')
    if len(seq) != len(set(seq)):
        kinds.add('repeated')
    firsts = list(dict.fromkeys(seq))
    if firsts != [a for a in chain if a in firsts]:
        kinds.add('reordered')
    return kinds


def runs_in(rows, t0):
    """Agent runs that ended at or after t0. A run is the steps up to and including its sleep step, so a run that
    began before t0 is counted whole, and a run still going on is not counted."""
    out, cur = [], []
    for e in rows:
        cur.append(e)
        if e.get('action') == 'sleep':
            if e.get('ts', 0) >= t0:
                out.append(cur)
            cur = []
    return out


def plan_due(run, *, required_only=False):
    """The plan step of a run (the v1.50 gate) -> (tools plan marked due, in its order; tools it left out), or None
    when the run has no plan result that can be read. An observation is cut at 2,000 chars, so it is read by pattern."""
    for e in run:
        o = str(e.get('observation') or '')
        m = re.search(r'"due": \[([^\]]*)\]', o)
        if e.get('action') == 'plan' and m and '"ok": true' in o[:40]:
            if required_only and '"supply_open":' not in o:
                continue
            s = re.search(r'"skip": \{(.*)', o, re.S)
            return re.findall(r'"([a-z_]+)"', m.group(1)), re.findall(r'"([a-z_]+)": "', s.group(1)) if s else []
    return None


def kit_failures(p):
    """'model call failed' lines of the kit log -> ([(ts, is a timeout)], ts of the first line). The log writes
    HH:MM:SS only, so the dates are rebuilt backwards from the file's mtime: read from the end, a clock time later
    than the line after it (by more than 10 min, lines of two threads can swap) means a midnight in between. A
    silence of a whole day in the log would be missed."""
    try:
        mt = os.path.getmtime(p)
        lines = open(p, errors='replace').readlines()
    except Exception:
        return None, None
    lt = time.localtime(mt)
    prev = lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec
    day, out, first = mt - prev, [], None
    for l in reversed(lines):
        m = re.match(r'(\d\d):(\d\d):(\d\d) ', l)
        if not m:
            continue
        sec = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        if sec - prev > 600:
            day -= 86400
        prev, first = sec, day + sec
        if 'model call failed' in l:
            out.append((day + sec, 'imeout' in l or 'timed out' in l))
    return out, first


ticks = jl(MD + '/state.jsonl', 400)
st = [s for s in ticks if s.get('ts', 0) >= since]
first, last = (st[0], st[-1]) if st else ({}, {})
goal = rd(AG + '/agent.json', {}).get('goal', '')
autonomous = '[가게 자율성]' in goal
expected = toolsource.visible(goal)
tools = sorted(t for t in os.listdir(AG + '/tools') if os.path.isdir(f'{AG}/tools/{t}') and not t.startswith('.'))
idx = rd(AG + '/tools/index.json', {})
rx = jl(AG + '/logs/react.jsonl', 40000)
steps = [e for e in rx if e.get('ts', 0) >= since]
calls = collections.Counter(e.get('action') for e in steps)
fails = collections.Counter(e.get('action') for e in steps if '"ok": false' in str(e.get('observation', ''))[:40])
forge = [f for f in jl(AG + '/logs/forge.jsonl', 300) if f.get('ts', 0) >= since]
audit = {}
for t in sorted(set(tools) | set(expected)):
    i = idx.get(t, {})
    audit[t] = {'in_goal': t in expected, 'loaded': t in tools, 'calls': calls.get(t, 0), 'fails': fails.get(t, 0),
                'life_fail_rate': round(i.get('fails', 0) / max(1, i.get('uses', 0)), 3), 'last_use_min': round((now - i['last']) / 60) if i.get('last') else None,
                'forges': [(f.get('version'), f.get('passed'), (f.get('error') or '')[:120]) for f in forge if f.get('tool') == t]}
ap = rd(AG + '/data/refunds_approved.json', []); dn = rd(AG + '/data/refunds_done.json', [])
dids = {x.get('id') for x in dn}
cb = rd(AG + '/data/customer_book.json', {}); regs = rd(AG + '/data/regulars.json', {}).get('buyers', {})
dem = jl(AG + '/data/demand.jsonl', 3000)
dw = [d for d in dem if d.get('ts', 0) >= since]
try:
    notes = open(AG + '/notes.md', errors='replace').read()
except Exception:
    notes = ''

# ---- efficiency: each metric is {group, id, ko, en, value, n, period, detail}
WIN, DAY, NOW = f'{H:g}h {dhm(since)}~{hm(now)}', f'24h {dhm(now - 86400)}~{hm(now)}', f'now {dhm(now)}'
eff = []


def M(group, id, ko, en, value, n, period, detail=''):
    eff.append({'group': group, 'id': id, 'ko': ko, 'en': en, 'value': value, 'n': n, 'period': period, 'detail': detail})


top = lambda c, k=6: ', '.join(f'{a} {b}' for a, b in collections.Counter(c).most_common(k)) or 'none'
para, chain, opt = fixed_order(goal, expected)
runs = runs_in(rx, since)
rsteps = [e for r in runs for e in r]
blocks = code_blocks(goal)
old_goal = next((s['goal_chars'] for s in reversed(ticks)
                 if 'goal_chars' in s and now - 12600 <= s.get('ts', 0) <= now - 10800), None)
M('context', 'goal_chars', '목표 글자 수', 'goal text read at every run start, chars', len(goal), 1, NOW,
  f'3 h earlier {old_goal} chars' if old_goal is not None else '')
M('context', 'goal_code_pct', '목표 중 원문 코드 블록 비율(%)', 'share of the goal that is verbatim tool code, %',
  pc(sum(blocks.values()), len(goal)), len(blocks), NOW, f'{sum(blocks.values())} chars in {len(blocks)} blocks; largest: {top(blocks, 3)}')
ob = [sum(len(str(e.get('observation') or '')) for e in r) for r in runs]
one = [len(str(e.get('observation') or '')) for e in rsteps]
M('context', 'obs_chars_per_run', '실행당 observation 글자 합(평균)', 'tool output read per run, chars (mean of the per-run sums)',
  round(statistics.mean(ob)) if ob else None, len(ob), WIN,
  f'median {round(statistics.median(ob))}, max {max(ob)}; steps per run mean {round(len(rsteps) / len(runs), 1)}; largest single observation {max(one)} chars, {one.count(max(one))} of {len(one)} at that size' if ob else 'no finished run in the window')
previous_runs = [r for r in runs_in(rx, since - H * 3600) if r[-1].get('ts', 0) < since]
previous_obs = [sum(len(str(e.get('observation') or '')) for e in r) for r in previous_runs]
M('context', 'obs_chars_per_run_previous', '직전 창 실행당 observation 글자 합(평균)',
  'tool output read per run in the preceding window, chars', round(statistics.mean(previous_obs)) if previous_obs else None,
  len(previous_obs), f'{H:g}h {dhm(since - H * 3600)}~{hm(since)}')
allowed = set(expected) | set(chain) | {w for w in ('reply', 'sleep') if w in para}
off = [e.get('action') for e in steps if e.get('action') not in allowed]
M('wasted_calls', 'off_list_call_pct', '[매 실행]에 없는 도구 호출 비율(%)', "calls to tools the goal's per-run paragraph does not name, % of calls",
  None if autonomous else pc(len(off), len(steps)), len(steps), WIN,
  'autonomous tools are allowed' if autonomous else f'{len(off)} calls: {top(off)}')
dup, follow = collections.Counter(), 0
for r in runs:
    seq = [e.get('action') for e in r if e.get('action') in chain]
    follow += sum(1 for a, b in zip(seq, seq[1:]) if b in opt.get(a, ()))
    for (a, _), k in collections.Counter((e.get('action'), json.dumps(e.get('args'), sort_keys=True, ensure_ascii=False)) for e in r).items():
        if k > 1:
            dup[a] += k - 1
M('wasted_calls', 'dup_call_pct', '같은 실행 안 중복 호출 비율(%)', 'repeats of a call in the same run (same tool and args), % of calls',
  pc(sum(dup.values()), len(rsteps)), len(rsteps), WIN, f'{sum(dup.values())} repeats in {len(runs)} runs: {top(dup)}; {follow} calls are the follow-up the goal itself allows ({"; ".join(f"{b} after {a}" for a, v in opt.items() for b in sorted(v)) or "none written"})')
th = [len(str(e.get('thought') or '')) for e in steps]
M('judgment', 'thought_chars_mean', 'thought 평균 글자 수', 'thought length per step, chars (mean)',
  round(statistics.mean(th), 1) if th else None, len(th), WIN, f'median {round(statistics.median(th))}, max {max(th)}' if th else '')
pl = [plan_due(r, required_only=autonomous) for r in runs]
kinds = [order_kinds([e.get('action') for e in r], p[0] if p else chain, opt) for r, p in zip(runs, pl)]
M('judgment', 'order_differs_pct', '도구 순서가 고정 순서와 다른 실행 비율(%)', "runs whose tool order differs from the goal's fixed order, %",
  pc(sum(1 for k in kinds if k), len(runs)) if chain else None, len(runs) if chain else 0, WIN,
  (f"repeated {sum('repeated' in k for k in kinds)}, skipped {sum('skipped' in k for k in kinds)}, reordered {sum('reordered' in k for k in kinds)} (a run can be in more than one); "
   f"{len({tuple(e.get('action') for e in r) for r in runs})} distinct call sequences; fixed order {chain[0]} > ... > {chain[-1]} ({len(chain)} steps)" + (f'; {sum(1 for p in pl if p)} runs are compared with their own plan due list instead' if any(pl) else '')) if chain else 'the goal has no arrow order in its per-run paragraph')
# plan gate (v1.50): does the shop call what plan marks due, and only that
skipped, extra, okf, due_n, call_n, over = collections.Counter(), collections.Counter(), 0, 0, 0, 0
for r, p in zip(runs, pl):
    if not p:
        continue
    acts = [e.get('action') for e in r]
    found = any(e.get('action') == 'refund_check' and '"new": [[' in str(e.get('observation')) for e in r)
    due_n += len(p[0]); skipped.update(t for t in p[0] if t not in acts)
    seen, ex = set(), 0
    for i, a in enumerate(acts):
        if a in ('plan', 'sleep', 'reply', 'forge_tool', 'read_tool'):
            continue
        call_n += 1
        if a not in p[0] or a in seen:
            ex += 1
            if (a == 'refund' and found and a not in seen) or (i and a in opt.get(acts[i - 1], ())):
                okf += 1
            else:
                extra[a] += 1
        seen.add(a)
    over += ex > 2
pn = sum(1 for p in pl if p)
M('plan', 'plan_runs_pct', 'plan을 부른 실행 비율(%)', 'runs that called plan and got a due list, %', pc(pn, len(runs)), len(runs), WIN,
  '' if pn else 'no run in the window called plan (the goal has no plan gate, or the tool is missing)')
M('plan', 'plan_due_skipped_pct', 'plan이 due로 표시했는데 안 부른 비율(%)', 'tools plan marked due that the run did not call, % of due marks',
  pc(sum(skipped.values()), due_n), due_n, WIN, f'{sum(skipped.values())} skipped: {top(skipped)}' if pn else '')
M('plan', 'plan_not_due_called_pct', 'due가 아닌데 부른 호출 비율(%)', 'calls to a tool plan did not mark due, or a second call of a tool, % of tool calls in the runs with a plan',
  None if autonomous else pc(sum(extra.values()), call_n), call_n, WIN,
  (f'{sum(extra.values())} calls: {top(extra)}; {okf} more are the follow-ups the goal allows (inventory_sync after restock, refund after refund_check found a new one); '
   f'{over} of {pn} runs went over the budget of 2 calls outside the due list') if pn and not autonomous
  else 'optional actions are allowed' if autonomous else '')
bad = [e for e in steps if '"ok": false' in str(e.get('observation', ''))[:40]]
M('tools', 'tool_fail_pct', '도구 실패율(%)', 'tool calls that returned ok false, %', pc(len(bad), len(steps)), len(steps), WIN,
  f'{len(bad)} failed: {top(e.get("action") for e in bad)}')
M('tools', 'tool_timeouts', '도구 timeout 횟수', 'failed tool calls that name a timeout, count',
  sum(1 for e in bad if re.search(r'timed? ?out|시간 ?초과', str(e.get('observation'))[:600], re.I)), len(steps), WIN)
fg = jl(AG + '/logs/forge.jsonl', 100000)
for name, ko, rows, period in (('24h', '24시간', [f for f in fg if f.get('ts', 0) >= now - 86400], DAY),
                               ('all', '전체', fg, f'all {dhm(fg[0].get("ts"))}~{dhm(now)}' if fg else 'all')):
    ff = [f for f in rows if not f.get('passed')]
    M('tools', f'forge_fail_pct_{name}', f'forge 실패율(%), {ko}', f'tool builds that failed their test, % ({name})', pc(len(ff), len(rows)), len(rows), period,
      f'{len(ff)} failed: {top(f.get("tool") for f in ff)}')
secs = [f[k] for f in fg for k in ('seconds', 'duration', 'duration_s', 'elapsed', 'elapsed_s', 'took') if isinstance(f.get(k), (int, float))]
M('tools', 'forge_seconds_mean', 'forge 시간(초, 평균)', 'seconds per tool build (mean)', round(statistics.mean(secs), 1) if secs else None, len(secs),
  f'all {dhm(fg[0].get("ts"))}~{dhm(now)}' if fg else 'all', f'max {max(secs)}' if secs else f'forge.jsonl has no duration field (keys: {",".join(sorted(fg[-1])) if fg else "no rows"})')
kf, k0 = kit_failures(AG + '/logs/agent-kit.log')
for name, ko, t0, period in (('window', f'{H:g}시간', since, WIN), ('24h', '24시간', now - 86400, DAY), ('all', '전체', 0, f'all {dhm(k0)}~{dhm(now)}' if k0 else 'all')):
    hit = [x for x in kf or [] if x[0] >= t0]
    M('tools', f'model_timeouts_{name}', f'모델 timeout 횟수, {ko}', f'shop agent model calls that timed out, count ({name})',
      sum(1 for x in hit if x[1]) if kf is not None else None, sum(1 for e in rx if e.get('ts', 0) >= t0), period,
      f'{len(hit)} failed model calls of any kind (agent-kit.log); n = agent steps' if kf is not None else 'agent-kit.log could not be read')
model_3h = {
    'previous_3h': sum(now - 21600 <= ts < now - 10800 and timeout for ts, timeout in kf),
    'last_3h': sum(now - 10800 <= ts <= now and timeout for ts, timeout in kf),
} if kf is not None else {}
if model_3h:
    M('tools', 'model_timeouts_previous_3h', '직전 3시간 모델 timeout 횟수', 'model timeouts in the preceding 3 h',
      model_3h['previous_3h'], sum(now - 21600 <= e.get('ts', 0) < now - 10800 for e in rx),
      f'3h {dhm(now - 21600)}~{hm(now - 10800)}')
dp = rd(MD + '/deploys.json', [])
for name, ko, rows, period in (('24h', '24시간', [d for d in dp if d.get('ts', 0) >= now - 86400], DAY),
                               ('all', '전체', dp, f'all {dhm(dp[0].get("ts"))}~{dhm(now)}' if dp else 'all')):
    kept = [d for d in rows if d.get('status') == 'kept']; back = [d for d in rows if d.get('status') == 'rolled_back']
    M('meta', f'deploy_keep_pct_{name}', f'배포 유지율(%), {ko}', f'deploys kept / (kept + rolled_back), % ({name})', pc(len(kept), len(kept) + len(back)),
      len(kept) + len(back), period, f'kept {[d.get("version") for d in kept]}, rolled back {[d.get("version") for d in back]}, still on watch {len(rows) - len(kept) - len(back)}')
for source, group in (('all', dp), ('labpc', [d for d in dp if d.get('by') == 'meta-agent'])):
    verdicts = [d['verdict']['pass'] for d in group if isinstance(d.get('verdict', {}).get('pass'), bool)]
    pending = sum(bool(d.get('check')) and not d.get('verdict') for d in group)
    M('meta', f'deploy_check_hit_pct_{source}', '배포 확인 기준 적중률(%)',
      f'deploy checks passed / judged, % ({source})', pc(sum(verdicts), len(verdicts)), len(verdicts), 'all',
      f'passed {sum(verdicts)}, failed {len(verdicts) - sum(verdicts)}, pending {pending}')
sd = jl(MD + '/agent/decisions_scored.jsonl', 100000)
for src in sorted({s.get('source', 'labpc') for s in sd}) or ['all']:
    mine = [s for s in sd if s.get('source', 'labpc') == src]
    r, w = sum(1 for s in mine if s.get('verdict') == '맞음'), sum(1 for s in mine if s.get('verdict') == '틀림')
    M('meta', f'decision_hit_pct_{src}', f'결정 적중률(%), {src}', f'decisions scored right / (right + wrong), % (source {src})', pc(r, r + w), r + w,
      f'all, decided {dhm(min(s.get("decision_ts") or s.get("scored_at") or now for s in mine))}~{dhm(now)}' if mine else 'all (decisions_scored.jsonl has no row yet)',
      f'right {r}, wrong {w}, not judgeable {len(mine) - r - w}')
M('memory', 'notes_chars', 'notes.md 글자 수', "the shop agent's notes, chars", len(notes), 1, NOW)
ls = rd(AG + '/data/lessons.json', None)
M('memory', 'lessons_items', 'lessons 항목 수', "entries in the shop's data/lessons.json", len(ls) if isinstance(ls, (list, dict)) else None, 1 if isinstance(ls, (list, dict)) else 0, NOW,
  '' if isinstance(ls, (list, dict)) else 'data/lessons.json not found')
pb = rd(AG + '/data/playbook.json', None)
items = pb if isinstance(pb, list) else next((v for k in ('items', 'entries', 'bullets') for v in [pb.get(k)] if isinstance(v, (list, dict))), pb) if isinstance(pb, dict) else None
items = list(items.values()) if isinstance(items, dict) else items
M('memory', 'playbook_items', 'playbook 항목 수', "entries in the shop's data/playbook.json", len(items) if items is not None else 0, 1 if items is not None else 0, NOW,
  '' if items is not None else 'data/playbook.json not found (no playbook yet)')
cnt = [x for x in items or [] if isinstance(x, dict) and isinstance(x.get('helpful'), (int, float))]
M('memory', 'playbook_helpful_pct', 'playbook 중 helpful>0 항목 비율(%)', 'playbook entries with helpful > 0, %',
  pc(sum(1 for x in cnt if x['helpful'] > 0), len(cnt)), len(cnt), NOW)

# ---- regulars (a regular: a buyer with an earlier purchase from us). Stock at the time of an ask is rebuilt
# backwards from the current stock, the same way the regular_model tool does it: units bought (book.jsonl, at the
# unit's supplied_at), units expired (book.jsonl, at the row's ts) and units sold (customer_book hist, at the settle
# time; book.jsonl's sold rows are written a run late and miss units). The ask test is the tool's too: a word of the
# SKU's name is in the message and the sizes (5kg, 20구) do not contradict; the SKU is one the buyer bought from us.
hist = cb.get('hist', {})
first_us = {b: min((x[0] for x in h if x[1]), default=None) for b, h in hist.items()}
bk = jl(AG + '/data/book.jsonl', 3000)
units = rd(AG + '/data/stock.json', {}); units = units.get('units', []) if isinstance(units, dict) else units
have = collections.Counter(u.get('sku') for u in units)
moves = [(u.get('supplied_at') or b.get('ts', 0) if k == 'bought' else b.get('ts', 0), u.get('sku'), 1 if k == 'bought' else -1)
         for b in bk for k in ('bought', 'expired') for u in b.get(k) or []] + [(x[0], x[2], -1) for h in hist.values() for x in h if x[1]]
names = {c.get('sku'): c.get('name', '') for c in rd(AG + '/data/catalog.json', [])}
STOPW = {'국산', '국내산', '상등급', '대용량', '일반', '냉장', '냉동', '상온', '구이용'}
sizes = lambda x: set(re.findall(r'\d+(?:k?g|m?l|구)', x.lower().replace(' ', '')))
ask_n, ask_out, ask_miss, per_sku = 0, 0, 0, {}
for d in dw:
    text, t = str(d.get('text')), d.get('ts', 0)
    for s in {x[2] for x in hist.get(d.get('from'), []) if x[1] and x[0] < t}:
        nm = names.get(s, '')
        if any(w in text for w in re.findall('[가-힣]{2,}|쌀', nm) if w not in STOPW) and not (sizes(text) and sizes(nm) and not sizes(text) & sizes(nm)):
            zero = have[s] - sum(e[2] for e in moves if e[1] == s and e[0] > t) <= 0
            v = per_sku.setdefault(s, [0, 0]); v[0] += zero; v[1] += 1
            ask_n += 1; ask_out += zero; ask_miss += s not in (d.get('skus_offered') or [])
M('regulars', 'regular_stockout_pct', '단골 품절률(%)', 'asks by a regular for a SKU they bought from us before, made while we had no unit of it, % of such asks',
  pc(ask_out, ask_n), ask_n, WIN, f'{ask_out} of {ask_n} asks with stock 0 (stock rebuilt from book.jsonl buys and expiries and sales from the ledger copy); the SKU was not in the offer in {ask_miss} asks (also wrong grade, reserved, or only mentioned); '
  f'out/asks by SKU: {", ".join(f"{names.get(s, s)[:12]} {v[0]}/{v[1]}" for s, v in sorted(per_sku.items(), key=lambda kv: (-kv[1][0], -kv[1][1]))[:6]) or "none"}')
signed = {d.get('unit'): d for d in dem if d.get('order_signed') and d.get('unit')}
rev, reg_rev, matched, sold_n = 0, 0, 0, 0
for b in bk:
    for u in (b.get('sold') or []) if b.get('ts', 0) >= since else []:
        sold_n += 1
        d = signed.get(u.get('unit'))
        if d:
            price = (d.get('prices_offered') or [0])[0]; f0 = first_us.get(d.get('from'))
            matched += 1; rev += price; reg_rev += price if f0 is not None and f0 < d.get('ts', 0) else 0
cnt = [(i, x[0]) for h in hist.values() for i, x in enumerate(sorted(x for x in h if x[1]))]
tot_n = sum(1 for i, t in cnt if t >= since); rep_n = sum(1 for i, t in cnt if t >= since and i >= 1); rep2_n = sum(1 for i, t in cnt if t >= since and i >= 2)
M('regulars', 'regular_sales_share_pct', '단골 매출 비중(%)', 'revenue from buyers who had bought from us before, % of revenue of the units sold in the window',
  pc(reg_rev, rev), matched, WIN, f'{reg_rev} of {rev} credits; n = sold units matched to their signed checkout in demand.jsonl ({matched} of {sold_n} sold); '
  f'by count in the ledger copy: {rep_n} of {tot_n} settles ({pc(rep_n, tot_n)}%), from buyers with 2+ earlier purchases {rep2_n} ({pc(rep2_n, tot_n)}%)')

card_path = AG + '/card.json'
try:
    card_mtime = os.path.getmtime(card_path)
except OSError:
    card_mtime = None
channels = market_channels(now, since, steps, dw, bk, units, rd(AG + '/data/prices.json', {}),
                           rd(AG + '/data/forum_mentions.json', None), rd(card_path, None), card_mtime)

market_metrics = None
if len(sys.argv) >= 4:
    from agent.market_metrics import measure_market
    from agent.sealed_ledger import hydrate_rows

    start, end = map(int, sys.argv[2:4])
    ledger_path = MD + '/agent/cache/ledger_tail.jsonl'
    try:
        with open(ledger_path) as f:
            ledger = [json.loads(line) for line in f]
        market_metrics = measure_market(hydrate_rows(ledger, AG), dem, bk, end, start)
    except (OSError, ValueError, KeyError) as exc:
        market_metrics = {'error': f'{type(exc).__name__}: {str(exc)[:150]}'}
out = {
    'rank_observation': rd(MD + '/rank_observation/latest.json', None),
    'channels': channels,
    'market_metrics': market_metrics,
    'ts': int(now), 'hours': H,
    'watchdog': {'ticks': len(st), 'first': {k: first.get(k) for k in ('ts', 'rank', 'cash', 'sales_2h', 'stock_cost')}, 'last': last,
                 'alerts': [a for a in jl(MD + '/alerts.jsonl') if since <= a.get('ts', 0) <= now]},
    'deploys': rd(MD + '/deploys.json', [])[-4:],
    'deploys_24h': sum(1 for d in rd(MD + '/deploys.json', []) if d.get('ts', 0) >= now - 86400),
    'tools': audit, 'extra_tools': [t for t in tools if t not in expected],
    'context': {'goal_chars': len(goal), 'goal_chars_previous_3h': old_goal, 'model_timeouts_3h': model_3h,
                'goal_and_timeouts_rising': old_goal is not None and len(goal) > old_goal and bool(model_3h)
                and model_3h['last_3h'] > model_3h['previous_3h'], 'notes_chars': len(notes), 'notes_head': notes[:400],
                'demand_lines': len(dem), 'steps': len(steps), 'write_note_calls': calls.get('write_note', 0),
                'model_timeouts': sum(1 for l in open(HOME + '/run.log', errors='replace').readlines()[-3000:] if 'model call failed' in l)},
    'refunds': {'approved': len(ap), 'paid': sum(1 for x in dn if x.get('tx')), 'pending': sum(1 for x in ap if x.get('id') not in dids),
                'errors': [x['id'] for x in dn if not x.get('tx')], 'review': len(jl(AG + '/data/refund_review.jsonl')),
                'claims_window': sum(1 for r in jl(AG + '/data/refund_requests.jsonl') if r.get('ts', 0) >= since)},
    'customers': {'asks_window': len(dw), 'signed_window': sum(1 for d in dw if d.get('order_signed')), 'regulars': len(regs),
                  'summary': cb.get('summary', {})},
    'restock_last': rd(AG + '/data/restock.json', {}).get('log', [])[-8:],
    'score': {} if toolsource.CLEAN_LAYOUT in goal else rd(AG + '/data/score.json', {}),
    'regulars_model': {k: v for k, v in rd(AG + '/data/forecast.json', {}).items() if k in ('ts', 'wallet', 'hit')},
    'efficiency': eff,
}
print(json.dumps(out, ensure_ascii=False))
