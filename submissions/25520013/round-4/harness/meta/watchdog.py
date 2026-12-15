#!/usr/bin/env python3
"""Layer 1 of the lee-sungsoo meta-harness: a code-only watchdog, run by cron every 10 minutes.

It measures the shop (alive, rank, cash, sales, buys, tool health, refund backlog) and appends one line to
meta/state.jsonl. If the newest deploy in meta/deploys.json is still being watched, it rolls back to the
previous good version on any trigger:
  tool_load   20 min after the deploy a tool named in the goal's per-run list is missing from agent/tools
  cash_drop   cash + stock cost fell more than CASH_DROP since the deploy (refunds paid are not counted; nor, up to the
              entry's cash_drop_allow, the loss cost - price on units of its clear_units sold since the deploy: the
              owner-approved goods clearance, 2026-12-03 14:46)
  sales_half  2 h after the deploy, our market share is below half its baseline and fell by more than 2 standard
              errors. Fall back to raw shop counts if the public ledger cannot cover both windows.
  timeout_rise  at the verdict, the shop's model-call timeouts (agent-kit.log) or tool calls that failed naming a timeout
              (react.jsonl) since the deploy exceed those of the same-length window before it by TIMEOUT_RISE or more.
              This replaced the 56,000-char goal cap (owner 2026-12-03, "이대로 풀기"): v1.43 at 58k chars had timed out
              in forge, so a bigger goal is now allowed and its cost is watched instead. Only entries with
              watch_rules == 2 are judged on it; rules 5 alerts on overload and rolls back on hard 4xx or no steps.
              A provider-only HTTP 5xx outage holds the release for the next tick. A first window entirely
              lost to 5xx requires another full 600 seconds from the first successful model step.
10-minute check (check10, owner 2026-12-03): from CHECK10_S after the deploy, every tick until it passes, the watchdog
records whether the shop is alive, no tool of the per-run list is missing and every tool deploy.py installed itself still
equals the goal's block. `check10_ok_at` in the entry is what lets the next deploy go out (deploy.py, limits.py); a
check that never passes ends in tool_load at TOOL_GRACE_S as before.
Evaluation window: an entry may carry `eval_h` (set by whoever deployed, 1 to EVAL_MAX_H hours); the kept verdict
waits that long (default WATCH_S). sales_half still reads the first 2 h.
With no trigger 2 h after the deploy, the deploy is marked kept and becomes the last good version, and any older deploy
still marked watch under it (deployed over it by an owner exception) is kept with it (close_stack, `kept_with`).
After a rollback the next watch entry down is the newest one and is judged on its own at the next tick.
It never acts inside a supply window (it waits for the next tick) and never touches keys or wallets.

Single-tool repair (pin_check), every tick while no deploy is being watched: after a deploy is kept nothing rolls back,
and a slim goal no longer carries the code of its pinned tools, so the shop cannot rebuild them. A tool named in the
goal's per-run list (or its [고정 도구] list) that is missing from agent/tools, or a pinned tool whose logic.py differs
from the saved original (meta/pinned/manifest.json, copied from the Mac's drafts/pinned), is put back alone from the
tools folder of the last kept snapshot and the event goes to meta/alerts.jsonl. The copy is used only when it is the
code the goal expects: the goal's verbatim block if it has one, else the manifest hash; a tool with neither is put back
only if no deploy rebuilt it after the snapshot. Otherwise it only alerts (once per change). It acts only outside a
supply window with 90 s to spare, at most PIN_MAX times per tool in 6 h, and restarts the shop (tmux kill-session/new,
as deploy.py does) only when the running kit did not load that tool. `watchdog.py --pin-dry` prints what this check
sees and would do, and changes nothing.

Tools deploy.py installed itself (owner decision 2026-12-03; `direct` in meta/deploys.json, copy in meta/direct/): the
shop must not replace them with its own code. Such a tool is checked like a pinned one even though its block is in the
goal, and from the tick after the deploy, also while that deploy is being watched: when its logic.py differs from the
goal's block (or the tool is gone) it is put back from deploy.py's copy, which is used only while it equals the goal's
block (else the manifest hash). Other tools still wait until the watch ends, because a rollback may replace them.

Sales counts use public settlement times. For sealed sales, revenue uses the shop's verified ledger proofs.
The book remains a cross-check.
"""
import gzip, hashlib, json, math, os, re, shutil, subprocess, sys, time, urllib.request
from collections import Counter
from pathlib import Path
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent / "agent"))
import autonomy
import policy_store
import scoring
import sealed_ledger
import startup_retry
import toolsource

HOME = os.path.expanduser('~/r4-v1'); AG = HOME + '/agent'; MD = HOME + '/meta'
MARKET = 'https://market.ourolabs.ai'; OURS_URL = '<shop-public-url>'; NAME = 'lee-sungsoo'
CASH_DROP = 100000; WATCH_S = 7200; TOOL_GRACE_S = 1200; PIN_MAX = 3
CHECK10_S = 600; TIMEOUT_RISE = 2; EVAL_MIN_H = 1; EVAL_MAX_H = 6
GATEWAY_ERRORS = frozenset({'502', '504'})
TRANSIENT_DESK_ERRORS = GATEWAY_ERRORS | {'503', 'timeout'}
DESK_FAILURES = TRANSIENT_DESK_ERRORS | {'429', '5xx', 'failure'}
CLIENT_FAILURES = frozenset({'403', '4xx'})
MODEL_SUCCESSES = frozenset({'step', 'forge', 'sleep'})


def get(path):
    with urllib.request.urlopen(MARKET + path, timeout=25) as r:
        return json.load(r)


def rd(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def wr(p, obj):
    tmp = p + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def alive():
    return subprocess.run(['tmux', 'has-session', '-t', 'r4v1'], capture_output=True).returncode == 0


def ledger(wd, now):
    """Keeps shop settlements, supplies and market settlements for the last 8 h."""
    cursor = wd.get('cursor', 50000)
    after = cursor
    cache = Path(AG) / 'data' / 'archive' / 'sealed'
    st = []
    for row in wd.get('settles', []):
        if len(row) == 3:
            event = sealed_ledger.hydrate(row[2], cache)
            if event is not row[2]:
                row = [row[0], event['data'].get('amount')]
        st.append(row)
    sp = list(wd.get('supplies', []))
    market = list(wd.get('market_settles', []))
    since = wd.get('market_since')
    keep = now - 8 * 3600
    if since is None:
        # Bootstrap from the metacycle's public ledger cache, then close any gap to the head by sequence.
        try:
            with open(MD + '/agent/cache/ledger_tail.jsonl') as f:
                cached = [json.loads(line) for line in f]
            if cached and cached[-1]['ts'] >= keep:
                since = cached[0]['ts']
                after = min(cursor, cached[-1]['seq'])
                market = [[e['ts'], (OURS_URL in str(e['data'].get('shop')) or e['data'].get('shop') == NAME)] for e in cached
                          if e['seq'] <= after and e['ts'] >= keep and e['kind'] == 'settle']
                if after < cached[0]['seq']:
                    since = None
        except (OSError, ValueError, KeyError, TypeError):
            since, after, market = None, cursor, []
    for _ in range(30):
        page = get(f'/api/ledger?after={after}')
        for e in page:
            if e['seq'] != after + 1:
                raise ValueError('noncontiguous public ledger')
            after = e['seq']
            if since is None:
                since = e['ts']
            if e.get('round', 4) != 4:
                continue
            d = e.get('data', {})
            if e.get('kind') == 'settle':
                ours = OURS_URL in str(d.get('shop')) or d.get('shop') == NAME
                market.append([e['ts'], ours])
                if ours and after > cursor:
                    resolved = sealed_ledger.hydrate(e, cache)
                    if 'sealed' in d and resolved is e:
                        st.append([e['ts'], None, e])
                    else:
                        st.append([e['ts'], resolved['data'].get('amount') or 0])
            if after > cursor and e.get('kind') == 'supply' and d.get('shop') == NAME:
                sp.append([e['ts'], d.get('total') or 0])
        if len(page) < 500:
            break
    else:
        raise RuntimeError('watchdog ledger page limit reached before the head')
    wd.update(cursor=after, settles=[s for s in st if s[0] >= keep], supplies=[s for s in sp if s[0] >= keep],
              market_settles=[s for s in market if s[0] >= keep],
              market_since=max(since, keep) if since is not None else None, market_checked_at=now)


def book_sales(since):
    """(units sold since `since`, their revenue) from the shop's own book, priced by the last signed checkout."""
    sold = book_sold(since)
    return len(sold), sum(sold.values())


def clear_loss(dep):
    """Approved clearance loss since the deploy: sum of cost - price over its clear_units sold, capped at cash_drop_allow."""
    cu = dep.get('clear_units') or {}
    if not cu:
        return 0
    sold = book_sold(dep['ts'])
    return min(dep.get('cash_drop_allow') or 0, sum(max(0, c - sold[u]) for u, c in cu.items() if sold.get(u)))   # a sale with no known price is not excused


def book_sold(since):
    """{unit: price} of the units sold since `since`, from the shop's own book, priced by the last signed checkout."""
    price = {}
    for line in open(AG + '/data/demand.jsonl').readlines()[-5000:]:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get('order_signed') and d.get('unit') and d.get('prices_offered'):
            price[d['unit']] = d['prices_offered'][0]
    sold = {}
    for line in open(AG + '/data/book.jsonl').readlines()[-600:]:
        try:
            b = json.loads(line)
        except ValueError:
            continue
        if (b.get('ts') or 0) >= since:
            sold.update((u['unit'], price.get(u['unit'], 0)) for u in b.get('sold') or [] if isinstance(u, dict))
    return sold


def expected_tools():
    g = rd(AG + '/agent.json', {}).get('goal', '')
    return toolsource.visible(g)


def measure(wd):
    now = time.time(); m = {'ts': int(now), 'alive': alive()}
    try:
        b = get('/api/board').get('shops', [])
        m['rank'] = next((s.get('rank', i + 1) for i, s in enumerate(b) if s.get('name') == NAME), None); m['n'] = len(b)
    except Exception as e:
        m['board_error'] = str(e)[:100]
    try:
        r = get('/api/restock'); m['window_open'] = bool(r.get('open'))
    except Exception:
        m['window_open'] = None
    try:
        last = json.loads(open(AG + '/data/book.jsonl').readlines()[-1])
        m.update(balance=last['balance'], start=last['start'], stock_cost=last.get('inventory_cost') or 0, book_ts=last['ts'])
        m['cash'] = m['balance'] - m['start']
    except Exception as e:
        m['book_error'] = str(e)[:100]
    try:
        ledger(wd, now)
        m['sales_2h'] = sum(1 for s in wd['settles'] if s[0] >= now - 7200)
        m['buys_2h'] = sum(s[1] for s in wd['supplies'] if s[0] >= now - 7200)
        settles = [s for s in wd['settles'] if now - 10800 <= s[0] <= now]
        m['sales_3h'] = len(settles)
        m['revenue_3h'] = (None if any(s[1] is None for s in settles)
                           else sum(s[1] for s in settles))
        m['buys_3h'] = sum(s[1] for s in wd['supplies'] if now - 10800 <= s[0] <= now)
    except Exception as e:
        m['ledger_error'] = str(e)[:100]
    try:
        m['sales_2h_book'], m['revenue_2h'] = book_sales(now - 7200)
    except Exception as e:
        m['book_sales_error'] = str(e)[:100]
    goal = rd(AG + '/agent.json', {}).get('goal', '')
    m['goal_chars'] = len(goal)
    tools = set(os.listdir(AG + '/tools')) if os.path.isdir(AG + '/tools') else set()
    loaded = loaded_tools()
    if loaded is not None or toolsource.MARKER in goal:
        tools &= loaded or set()
    m['tools_missing'] = [t for t in expected_tools() if t not in tools]
    st = rd(AG + '/tools/index.json', {})
    m['tool_fail_rate'] = {k: round(v.get('fails', 0) / max(1, v.get('uses', 0)), 3) for k, v in st.items() if v.get('uses')}
    ap = rd(AG + '/data/refunds_approved.json', []); dn = {x.get('id') for x in rd(AG + '/data/refunds_done.json', [])}
    m['refunds_pending'] = sum(1 for x in ap if x.get('id') not in dn)
    try:
        m['refund_review'] = sum(1 for _ in open(AG + '/data/refund_review.jsonl'))
    except Exception:
        m['refund_review'] = 0
    return m


def refunds_paid_since(ts):
    ap = {x['id']: x.get('credits', 0) for x in rd(AG + '/data/refunds_approved.json', [])}
    return sum(ap.get(x['id'], 0) for x in rd(AG + '/data/refunds_done.json', []) if x.get('tx') and x.get('ts', 0) >= ts)


def rehydrate_archives(data, sources):
    """Restore the old on-disk format when rolling back across the retention release."""
    data = Path(data)
    targets = {t for t in ('refund_check', 'customer_book')
               if t in (sources or {}) and 'data/archive' not in sources[t]['permission_yml']
               and (data / 'archive' / (t + '.first.json')).exists()}
    if not targets:
        return
    states = {t: json.loads((data / (t + '.json')).read_bytes()) for t in targets}
    occurrences = {buyer: Counter(map(tuple, history))
                   for buyer, history in states.get('customer_book', {}).get('hist', {}).items()}
    settled = states.get('refund_check', {}).get('settled', {})
    orders = states.get('refund_check', {}).get('orders', {})
    for archive in sorted((data / 'archive').glob('????-??.jsonl.gz')):
        with gzip.open(archive, 'rt', encoding='utf-8') as fh:
            for line in fh:
                kind, key, _, value, occurrence = json.loads(line)
                if 'refund_check' in states and kind in ('orders', 'settled'):
                    (orders if kind == 'orders' else settled).setdefault(key, value)
                if 'customer_book' in states and kind == 'hist':
                    counts = occurrences.setdefault(key, Counter())
                    row = tuple(value)
                    if counts[row] <= occurrence:
                        states['customer_book']['hist'].setdefault(key, []).append(value)
                        counts[row] += 1
    if 'refund_check' in states:
        states['refund_check']['settled'] = {key: row[:3] for key, row in settled.items()}
    for tool, state in states.items():
        wr(str(data / (tool + '.json')), state)


def restart_with(snap):
    """Restore the version's goal, installed tools and source directory, then restart."""
    snap = Path(snap)
    sources = toolsource.read(snap / 'toolsrc')
    goal = rd(snap / 'agent.json', {}).get('goal', '')
    if not goal or not (snap / 'tools').is_dir():
        raise ValueError('incomplete rollback snapshot')
    if toolsource.MARKER in goal:
        if not sources or set(sources) != set(toolsource.expected(goal)):
            raise ValueError('invalid or incomplete toolsrc in rollback snapshot')
        if toolsource.AUTONOMY_MARKER in goal:
            _, bad = autonomy.audit(snap, sources, Path(HOME, "market-kit/forge_runner.py"),
                                    analysis_forge=toolsource.ANALYSIS_FORGE in goal,
                                    required=toolsource.expected(goal))
        else:
            bad = [t for t, entry in sources.items() if not toolsource.verify(snap / "tools" / t, entry)]
        if bad:
            raise ValueError('invalid tools in rollback snapshot: ' + ', '.join(bad))

    active = Path(AG)
    stage = Path(tempfile.mkdtemp(prefix='.rollback-', dir=AG))
    keep = Path(tempfile.mkdtemp(prefix=time.strftime('failed-%m%d-%H%M-'), dir=Path(MD) / 'snap'))
    files = ('tools', 'toolsrc', 'agent.json')
    shutil.copytree(snap / 'tools', stage / 'tools')
    if toolsource.ANALYSIS_FORGE in goal:
        parse = autonomy.parser(Path(HOME, "market-kit/forge_runner.py"))
        for folder in (active / "tools").iterdir():
            if (not folder.name.startswith(".") and folder.is_dir() and folder.name not in sources
                    and not (stage / "tools" / folder.name).exists()
                    and not autonomy.analysis_errors(folder, parse)):
                shutil.copytree(folder, stage / "tools" / folder.name)
    shutil.copy2(snap / 'agent.json', stage / 'agent.json')
    if sources is not None:
        shutil.copytree(snap / 'toolsrc', stage / 'toolsrc')

    subprocess.run(['tmux', 'kill-session', '-t', 'r4v1'], capture_output=True)
    moved, installed = [], []
    version = 'previously installed'
    try:
        rehydrate_archives(active / 'data', sources)
        for name in files:
            if (active / name).exists():
                (active / name).rename(keep / name)
                moved.append(name)
            if (stage / name).exists():
                (stage / name).rename(active / name)
                installed.append(name)
        if (before_cap := rd(snap / "food_c_cap_before.json", None)) is not None:
            policy_store.restore_food_c_cap(active / "data/policy.json", before_cap)
        if toolsource.CONSOLIDATED not in goal:
            before = rd(snap / "consolidation_policy_before.json", None)
            if before is None:
                # An earlier fast release may be the selected rollback target.
                for successor in sorted((Path(MD) / "snap").glob("v*/consolidation_policy_before.json")):
                    before = rd(successor, None)
                    if before:
                        break
            previous_goal = rd(keep / "agent.json", {}).get("goal", "")
            if before and toolsource.CONSOLIDATED in previous_goal:
                policy_store.undo_consolidation(active / "data/policy.json", before)
        if toolsource.CLEAN_LAYOUT not in goal:
            from harness.legacy_archive import restore

            restore(snap, active)
        version = snap.name
    except (OSError, ValueError, KeyError, TypeError):
        for name in reversed(installed):
            (active / name).rename(stage / name)
        for name in reversed(moved):
            (keep / name).rename(active / name)
        raise
    finally:
        try:
            startup_retry.launch(HOME, MD, version)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
    return str(keep)


def eval_s(dep):
    """Seconds until the kept verdict: the entry's eval_h clamped to EVAL_MIN_H..EVAL_MAX_H, else WATCH_S."""
    try:
        h = float(dep.get('eval_h'))
    except (TypeError, ValueError):
        return WATCH_S
    floor = WATCH_S if dep.get('evaluation_class') == 'trade' else EVAL_MIN_H * 3600
    return max(floor, int(min(EVAL_MAX_H, max(EVAL_MIN_H, h)) * 3600))


SLEEP_GRACE_S = 120


class DeclaredSleep(str):
    """A sleep event that retains its declared duration without changing event labels."""

    def __new__(cls, seconds):
        event = super().__new__(cls, 'sleep')
        event.seconds = seconds
        return event


def kit_events(p=None):
    """Read the kit's local-time log, reconstructing dates and retaining log order."""
    p = p or AG + '/logs/agent-kit.log'
    try:
        with open(p, encoding='utf-8', errors='replace') as log:
            mtime = os.fstat(log.fileno()).st_mtime
            lines = log.readlines()[-60000:]
    except OSError:
        return None
    lt = time.localtime(mtime)
    prev = lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec
    midnight = int(mtime) - prev
    events = []
    for line in reversed(lines):
        match = re.match(r'(\d\d):(\d\d):(\d\d) (.*)', line)
        if not match:
            continue
        hour, minute, second = map(int, match.groups()[:3])
        second += hour * 3600 + minute * 60
        if second - prev > 600:
            midnight -= 86400
        prev = second
        message = match[4]
        kind = None
        if message.startswith('[kit] agent_kit '):
            kind = 'start'
        elif message.startswith(('[mind] model call failed:', 'model call failed:')):
            http = re.search(r'HTTP(?: Error)? ([45][0-9]{2})\b', message)
            if http:
                code = http[1]
                kind = code if code in ('403', '429', '503') or code in GATEWAY_ERRORS else code[0] + 'xx'
            elif re.search(r'timeout|timed out', message, re.I):
                kind = 'timeout'
            else:
                kind = 'failure'
        elif message.startswith('[mind] forge_tool |'):
            kind = 'forge'
        elif message.startswith('[mind] sleeps '):
            duration = re.match(r'\[mind\] sleeps ([0-9]{1,4}) s:', message)
            seconds = int(duration[1]) if duration else 0
            kind = DeclaredSleep(seconds) if 30 <= seconds <= 3600 else 'sleep'
        elif message.startswith('[mind] run failed:'):
            kind = 'run_failed'
        elif re.match(r'\[mind\] [a-z][a-z0-9_]* \|', message):
            kind = 'step'
        if kind:
            events.append((midnight + second, kind))
    return list(reversed(events))


def kit_timeouts(p=None):
    events = kit_events(p)
    return None if events is None else [ts for ts, kind in events if kind == 'timeout']


def model_health(events, now, since=None, *, in_place=False):
    """Count every failed call, including 403, and require steps from this kit launch."""
    if events is None:
        return {'log_readable': False, 'steps': 0, 'failures_10m': 0, 'http_403_10m': 0,
                'peak_10m': 0, 'failures_since_deploy': 0, 'http_403_since_deploy': 0, 'forges': 0}
    before = [(ts, kind) for ts, kind in events if ts <= now]
    boot = next((index for index in range(len(before) - 1, -1, -1)
                 if before[index][1] == 'start'), None)
    start = before[boot][0] if boot is not None else None
    # A deploy must have a corresponding kit start. Earlier launches do not prove its liveness.
    active = before[boot + 1:] if boot is not None and (in_place or since is None or start >= since) else []
    if in_place:
        active = [(ts, kind) for ts, kind in active if ts >= since]
    failures = [(ts, kind) for ts, kind in before
                if kind in DESK_FAILURES | CLIENT_FAILURES and (since is None or ts >= since)]
    recent = [kind for ts, kind in failures if ts > now - CHECK10_S]
    # Adjacent cron ticks can split a burst. Inspect all overlapping intervals since the deployment.
    times = sorted(ts for ts, _ in failures if since is not None or ts > now - 2 * CHECK10_S)
    low = peak = 0
    for high, ts in enumerate(times):
        while ts - times[low] >= CHECK10_S:
            low += 1
        peak = max(peak, high - low + 1)
    return {'log_readable': True, 'kit_started_at': start,
            'steps': sum(kind == 'step' or isinstance(kind, DeclaredSleep) for _, kind in active),
            'failures_10m': len(recent), 'http_403_10m': recent.count('403'), 'peak_10m': peak,
            'failures_since_deploy': len(failures),
            'http_403_since_deploy': sum(kind == '403' for _, kind in failures),
            'forges': sum(kind == 'forge' and (since is None or ts >= since) for ts, kind in before)}


def deploy_intervals(deploys, version, until):
    """Return periods when this version ran, including later restorations."""
    changes = []
    for dep in deploys:
        start = scoring.deploy_started_at(dep)
        changes.append((start, dep.get('version')))
        end = dep.get('rolled_back_at')
        if end is not None:
            changes.append((end, dep.get('prev')))
    changes.sort(key=lambda entry: entry[0])
    return [(start, min(until, changes[i + 1][0]) if i + 1 < len(changes) else until)
            for i, (start, name) in enumerate(changes) if name == version and start < until]


def model_calls(events, start, end):
    """Count successful action responses and every logged model failure in [start, end)."""
    return {key: sum(start <= ts < end and kind in kinds for ts, kind in events)
            for key, kinds in (('successes', MODEL_SUCCESSES), ('failures', DESK_FAILURES | CLIENT_FAILURES),
                               ('http_503', {'503'}), ('desk_failures', DESK_FAILURES))}


def failure_ratio(counts):
    n = counts['successes'] + counts['failures']
    return counts['failures'] / n if n else None


def matched_baseline(events, deploys, start, end, deploy_start):
    """Use full v1.57a windows at the same KST clock time on earlier dates."""
    totals = {'successes': 0, 'failures': 0, 'windows': 0}
    if not events:
        return totals
    intervals = deploy_intervals(deploys, 'v1.57a', deploy_start)
    low = events[0][0]
    for days in range(1, max(1, (start - low) // 86400) + 1):
        a, b = start - days * 86400, end - days * 86400
        if a < low or not any(lo <= a < b <= hi for lo, hi in intervals):
            continue
        counts = model_calls(events, a, b)
        if failure_ratio(counts) is not None:
            totals['successes'] += counts['successes']
            totals['failures'] += counts['failures']
            totals['windows'] += 1
    return totals


def deploy_model_judgment(events, deploys, now, started, *, overload_rollback=True):
    """The rollout criteria and their evidence, based on post-restart calls."""
    events = events or []
    observed = [(ts, kind) for ts, kind in events if started <= ts <= now]
    hard = [ts for ts, kind in observed if kind in CLIENT_FAILURES]
    steps_in_run = 0
    empty_runs = 0
    empty_without_desk_failure = 0
    run_transients = 0
    gap_start = started
    sleep_until = None
    max_gap = 0
    for ts, kind in observed:
        if kind == 'start':
            steps_in_run = 0
            run_transients = 0
            gap_start = ts
            sleep_until = None
        elif kind in TRANSIENT_DESK_ERRORS:
            run_transients += 1
        elif kind in ('step', 'forge'):
            steps_in_run += 1
            max_gap = max(max_gap, ts - gap_start)
            gap_start = ts
            sleep_until = None
        elif kind in ('sleep', 'run_failed'):
            if kind == 'sleep':
                max_gap = max(max_gap, ts - gap_start)
                gap_start = ts
                sleep_until = ts + kind.seconds if isinstance(kind, DeclaredSleep) else None
            if steps_in_run == 0 and not isinstance(kind, DeclaredSleep):
                empty_runs += 1
                if sleep_until is None or ts >= sleep_until + SLEEP_GRACE_S:
                    empty_without_desk_failure += not run_transients
            steps_in_run = 0
            run_transients = 0
    current_gap = now - gap_start
    max_gap = max(max_gap, current_gap)
    reasons = []
    if hard:
        reasons.append(f'model HTTP 4xx except 429: {len(hard)} since deploy')
    if empty_without_desk_failure:
        reasons.append(f'zero successful model steps in {empty_without_desk_failure} completed run(s)')
    if sleep_until is not None:
        if now >= sleep_until + SLEEP_GRACE_S:
            reasons.append('zero successful model steps after declared sleep and 120-second grace')
    elif current_gap >= CHECK10_S:
        reasons.append('zero successful model steps for 10 minutes')
    out = {'reasons': reasons, 'sleep_until': sleep_until, 'hard_4xx': len(hard), 'empty_runs': empty_runs,
           'max_step_gap_s': max_gap, 'current_gap_s': current_gap,
           'desk_failures': sum(kind in DESK_FAILURES for _, kind in observed)}
    # Four adjacent five-minute buckets must all reach 50%; a burst in one alone is an alert.
    end = now + 1
    begin = end - 2 * CHECK10_S
    if begin >= started:
        period = CHECK10_S // 2
        buckets = [model_calls(observed, a, a + period) for a in range(begin, end, period)]
        ratios = [failure_ratio(bucket) for bucket in buckets]
        base = matched_baseline(events, deploys, begin, end, started) if all(
            ratio is not None and ratio >= 0.5 for ratio in ratios) else None
        total = {key: sum(x[key] for x in buckets) for key in ('successes', 'failures')}
        actual, baseline_ratio = failure_ratio(total), failure_ratio(base) if base is not None else None
        out['desk_20m'] = {'ratios_5m': ratios, 'ratio': actual, 'baseline': base,
                           'baseline_ratio': baseline_ratio}
        transient = sum(begin <= stamp < end and kind in TRANSIENT_DESK_ERRORS for stamp, kind in observed)
        healthy_with_transients = total['successes'] > 0 and transient == total['failures']
        if overload_rollback and not healthy_with_transients and baseline_ratio is not None and actual >= 2 * baseline_ratio:
            reasons.append(f'model failure ratio {actual:.1%} over 20 min vs matched v1.57a {baseline_ratio:.1%}')
    return out


def tool_timeouts(p=None):
    """Times of tool calls that returned ok false naming a timeout (react.jsonl), as measure.py's tool_timeouts counts."""
    p = p or AG + '/logs/react.jsonl'; out = []
    try:
        for l in open(p, errors='replace').readlines()[-40000:]:
            try:
                e = json.loads(l)
            except ValueError:
                continue
            o = str(e.get('observation', ''))
            if '"ok": false' in o[:40] and re.search(r'timed? ?out|시간 ?초과', o[:600], re.I):
                out.append(e.get('ts', 0))
    except OSError:
        return None
    return out


def timeout_rise(dep, now):
    """{'model': (before, after), 'tool': (before, after)} over the same-length windows around the deploy, and the
    trigger text when either rose by TIMEOUT_RISE or more (None when nothing rose or a log cannot be read)."""
    t0 = dep['ts']; L = now - t0; res = {}
    for name, ts in (('model', kit_timeouts()), ('tool', tool_timeouts())):
        if ts is None:
            continue
        res[name] = (sum(1 for t in ts if t0 - L <= t < t0), sum(1 for t in ts if t0 <= t <= now))
    hit = [f'{k} {b}->{a}' for k, (b, a) in res.items() if a - b >= TIMEOUT_RISE]
    return res, ('timeout_rise: ' + ', '.join(hit) + f' (same {round(L / 3600, 1)} h before vs after)') if hit else None


def check_autonomy(deployments):
    goal = rd(AG + "/agent.json", {}).get("goal", "")
    if toolsource.AUTONOMY_MARKER not in goal:
        return None
    active = next((d for d in reversed(deployments) if d.get("status") in ("watch", "kept")), {})
    last_rollback = max((d.get("rolled_back_at") or 0 for d in deployments), default=0)
    start = max(scoring.deploy_started_at(active), last_rollback)
    try:
        return autonomy.audit(Path(AG), toolsource.read(Path(AG, "toolsrc")) or {},
                              Path(HOME, "market-kit/forge_runner.py"), start=start,
                              analysis_forge=toolsource.ANALYSIS_FORGE in goal,
                              required=toolsource.expected(goal))
    except (ImportError, OSError, ValueError, TypeError) as exc:
        return {}, ["autonomy audit could not verify tools: " + type(exc).__name__]


MANAGED_PROGRAM_ERRORS = re.compile(
    r"^(?:AssertionError|AttributeError|ImportError|IndexError|KeyError|ModuleNotFoundError|"
    r"NameError|SyntaxError|TypeError|UnboundLocalError):"
)


def managed_program_start(dep, deployments):
    """Scope tool results to this activation, excluding errors in later releases before rollback."""
    started = scoring.deploy_started_at(dep)
    restored = max((d.get("rolled_back_at") or 0 for d in deployments
                    if d.get("status") == "rolled_back" and d.get("prev") == dep["version"]), default=0)
    if restored <= started:
        return started
    return min((ts for ts, event in kit_events() or [] if event == "start" and ts >= restored),
               default=restored)


def managed_program_errors(started, names):
    """Tool runner exceptions from our code, excluding normal rejections and remote IO errors."""
    failures = {}
    try:
        with open(AG + "/logs/react.jsonl", encoding="utf-8", errors="replace") as stream:
            for line in stream.readlines()[-4000:]:
                try:
                    entry = json.loads(line)
                    action = entry.get("action")
                    if action not in names or not started <= entry.get("ts", 0):
                        continue
                    obs = entry.get("observation")
                    obs = json.loads(obs) if isinstance(obs, str) else obs
                    if isinstance(obs, dict) and obs.get("ok") is False and obs.get("trace"):
                        error = obs.get("error")
                        if isinstance(error, str) and MANAGED_PROGRAM_ERRORS.match(error):
                            failures[action] = error[:100]
                except (AttributeError, ValueError, TypeError):
                    continue
    except OSError:
        pass
    return failures


PROVIDER_5XX = GATEWAY_ERRORS | {'503', '5xx'}


def provider_recheck_start(events, boot, now):
    """A full new window may start only after an exclusively 5xx first window."""
    if not boot or now < boot + CHECK10_S or (boot, 'start') not in (events or []):
        return None
    seen = False
    for ts, kind in events:
        if not boot <= ts <= now or (ts == boot and kind == 'start'):
            continue
        if kind in PROVIDER_5XX:
            if ts <= boot + CHECK10_S:
                seen = True
            continue
        if seen and ts > boot + CHECK10_S and kind == 'step':
            return ts
        return None
    return None


def provider_hold(m, dep, deps, why):
    """Defer only no-progress caused by provider HTTP 5xx. Never certify a boot."""
    health = m.get('deploy_model_health') or {}
    boot = health.get('kit_started_at')
    now = m['ts']
    if (not boot or not health.get('log_readable') or not m.get('alive')
            or m.get('tools_missing') or m.get('forged_quarantine')
            or health.get('forges') or health.get('http_403_since_deploy')
            or any(not (s.startswith('zero successful model steps ') or s.startswith('check10: '))
                   for s in why)):
        return None
    events = kit_events() or []
    if (boot, 'start') not in events:
        return None
    recent = [k for t, k in events if max(boot, now-CHECK10_S+1) <= t <= now and k != 'start']
    outage = bool(recent) and all(k in PROVIDER_5XX for k in recent)
    start = provider_recheck_start(events, boot, now)
    waiting = bool(start and now < start + CHECK10_S and not dep.get('check10_ok_at'))
    if not outage and not waiting:
        return None
    if any(k in CLIENT_FAILURES or k == 'forge' for t,k in events if boot <= t <= now):
        return None
    c = dep.get('check10') or {}
    if c.get('ts') != now:
        c = check10(m, dep, deps)
    if (not c.get('alive') or not c.get('forge_ok') or c.get('tools_missing')
            or c.get('direct_differs') or c.get('managed_program_errors')
            or any(not all(c.get(key, {}).values()) for key in
                   ('protected_tool_hashes', 'approved_trade_hashes', 'refund_hashes'))):
        return None
    if any(s.startswith('check10: ') for s in why) and not waiting:
        initial = [k for t,k in events if boot <= t <= boot+CHECK10_S and k != 'start']
        if (not initial or not all(k in PROVIDER_5XX for k in initial) or start
                or any(k not in PROVIDER_5XX for t,k in events if boot < t <= now)):
            return None
    return {'watching': dep['version'], 'judgment_pending': 'provider outage, hold',
            'provider_5xx': sum(k in PROVIDER_5XX for k in recent), 'recheck_start': start}


def check10(m, dep, deployments=()):
    """The 10-minute check: alive, no per-run tool missing, deploy.py's own installs equal the goal's blocks."""
    goal = rd(AG + '/agent.json', {}).get('goal', ''); man = rd(MD + '/pinned/manifest.json', {}); bad = []
    guard = m.get("autonomy_audit")
    if guard is None and toolsource.AUTONOMY_MARKER in goal:
        guard = check_autonomy(deployments or [dep])
    if guard is not None:
        protected, bad = guard
    elif dep.get('toolsrc'):
        try:
            sources = toolsource.read(Path(AG) / 'toolsrc') or {}
            bad = [t for t in expected_tools()
                   if t not in sources or not toolsource.verify(Path(AG) / 'tools' / t, sources[t])]
        except (OSError, ValueError, TypeError):
            bad = expected_tools() or ['toolsrc']
    else:
        for t, rec in sorted((dep.get('direct') or {}).items()):
            p = Path(AG) / 'tools' / t
            if dep.get('watch_rules', 1) >= 3:
                try:
                    names = ('logic.py', 'test.py', 'permission.yml')
                    got = {name: hashlib.sha256((p / name).read_bytes()).hexdigest() for name in names}
                    if (got['logic.py'] != rec.get('logic') or got['test.py'] != rec.get('test')
                            or rd(p / 'forge.json', {}).get('sha256') != got):
                        bad.append(t)
                except OSError:
                    bad.append(t)
            else:
                want, _ = expected_code(goal, man, t)
                if want and (not (p / 'logic.py').is_file() or file_sha(p / 'logic.py') != want):
                    bad.append(t)
    pins = toolsource.refund_pins(man, deployments, dep.get('owner_approval'))
    hashes = {tool: toolsource.folder_hashes(toolsource.installed(Path(AG) / 'tools', tool)) == expected
              for tool, expected in pins.items() if expected}
    if any(pins.values()) or dep.get('goal_chars_removed') or toolsource.refund_archive_approved(dep.get('owner_approval')):
        bad = sorted(set(bad) | {tool for tool in pins if not hashes.get(tool)})
    owner_hashes = {}
    for tool in ('restock', 'shop_desk'):
        version = next((record['version'] for record in reversed(deployments)
                        if record.get('status') in ('watch', 'kept') and tool in (record.get('direct') or {})), None)
        approved = (man.get(tool) or {}).get('owner_releases', {}).get(version)
        if approved:
            files = approved.get('files')
            installed = toolsource.installed(Path(AG) / 'tools', tool)
            owner_hashes[tool] = bool(files) and toolsource.folder_hashes(installed) == files
    if owner_hashes:
        bad = sorted(set(bad) | {tool for tool, matches in owner_hashes.items() if not matches})
    c = {'ts': m['ts'], 'alive': bool(m.get('alive')), 'tools_missing': m.get('tools_missing') or [], 'direct_differs': bad}
    if owner_hashes:
        c['approved_trade_hashes'] = owner_hashes
    if hashes:
        c['refund_hashes'] = hashes
    if guard is not None:
        c['protected_tool_hashes'] = protected
    if dep.get('goal_chars_removed') or toolsource.refund_archive_approved(dep.get('owner_approval')):
        started = scoring.deploy_started_at(dep)
        getter = {'model': kit_timeouts, 'tool': tool_timeouts}
        counts = {}
        for key, get_timeouts in getter.items():
            times = get_timeouts()
            if times is not None:
                counts[key] = [sum(left <= ts < left + CHECK10_S for ts in times)
                               for left in (started - CHECK10_S, started)]
        c['timeouts'] = counts
    if toolsource.CLEAN_LAYOUT in goal:
        c['managed_program_errors'] = managed_program_errors(managed_program_start(dep, deployments),
                                                             toolsource.visible(goal))
    c['ok'] = c['alive'] and not c['tools_missing'] and not bad and not c.get('managed_program_errors')
    if dep.get('goal_chars_removed'):
        c['ok'] = c['ok'] and len(counts) == 2 and all(after <= before for before, after in counts.values())
    if dep.get('watch_rules', 1) >= 3:
        health = m.get('deploy_model_health')
        if health is None:
            health = model_health(kit_events(), m['ts'], scoring.deploy_started_at(dep))
        c['model'] = health
        c['book_problem'] = scoring.book_problem(m, scoring.deploy_started_at(dep))
        c['book_ts'] = m.get('book_ts')
        if dep.get('watch_rules') >= 4:
            model = m.get('deploy_model_judgment')
            if model is None:
                model = deploy_model_judgment(kit_events(), deployments, m['ts'],
                                              scoring.deploy_started_at(dep), overload_rollback=dep['watch_rules'] == 4)
            c['model_judgment'] = model
            model_ok = bool(health['steps']) and not model['reasons']
        else:
            model_ok = health['steps'] > 0 and health['failures_since_deploy'] == 0
        forge_ok = not bad if guard is not None else health['forges'] == 0
        if guard is not None:
            started = scoring.deploy_started_at(dep)
            boot = max(started, health.get('kit_started_at') or started)
            events = kit_events()
            recheck = provider_recheck_start(events, boot, m['ts'])
            if recheck and dep.get('watch_rules', 1) >= 5 and dep.get('toolsrc'):
                c['provider_recheck_start'] = recheck
                boot = recheck
            cutoff = min(m['ts'], boot + CHECK10_S)
            window_health = health
            if c.get('provider_recheck_start'):
                model_ok = model_ok and cutoff == boot + CHECK10_S
                window_health = model_health(events, cutoff, boot, in_place=True)
                c['model_since_deploy'] = health
            elif cutoff < m['ts'] or boot > started:
                window_health = model_health(events, cutoff, boot)
                c['model_since_deploy'] = health
            c['model'] = window_health
            c['model_check10_until'] = cutoff
            calls = model_calls(events or [], boot, cutoff + 1)
            transient_events = Counter(kind for ts, kind in events or []
                                       if boot <= ts <= cutoff and kind in TRANSIENT_DESK_ERRORS)
            transient = sum(transient_events.values())
            gateway = sum(transient_events[kind] for kind in GATEWAY_ERRORS)
            failures = window_health['failures_since_deploy']
            desk_ok = (cutoff == boot + CHECK10_S and 0 < failures == transient == calls['failures']
                       and (not gateway or failures == 1)
                       and window_health['steps'] > 0 and bool(m.get('alive')))
            if desk_ok:
                c['model_check10_transient_alerts'] = dict(transient_events)
            c['model_check10_calls'] = calls
            c['model_check10_transient_failures'] = transient
            model_ok = (model_ok and window_health['steps'] > 0 and (not failures or desk_ok)
                        and window_health['http_403_since_deploy'] == 0)
        c['forge_ok'] = forge_ok
        c['ok'] = c['ok'] and model_ok and forge_ok and c['book_problem'] is None
    return c


def record_restored_check(m, deployments, events, active):
    """Verify a kept release's fresh boot after it was restored by a later rollback."""
    if not active or active.get('status') != 'kept':
        return
    restores = [d for d in deployments
                if d.get('status') == 'rolled_back' and d.get('prev') == active['version']
                and (d.get('rolled_back_at') or 0) >= scoring.deploy_started_at(active)]
    if not restores:
        return
    incident = max(restores, key=lambda d: d['rolled_back_at'])
    previous = active.get('recovery_check10') or {}
    now = m['ts']
    boot = model_health(events, now)['kit_started_at'] if events else None
    if not boot or boot < incident['rolled_back_at'] or now < boot + CHECK10_S:
        return
    if (previous.get('ok') and previous.get('rollback_at') == incident['rolled_back_at']
            and (previous.get('model') or {}).get('kit_started_at') == boot):
        return
    sample = dict(m, deploy_model_health=model_health(events, now, boot),
                  deploy_model_judgment=deploy_model_judgment(
                      events, deployments, now, boot, overload_rollback=active.get('watch_rules') == 4))
    check = check10(sample, dict(active, restarted_at=boot), deployments)
    active['recovery_check10'] = dict(check, rollback_version=incident['version'],
                                    rollback_at=incident['rolled_back_at'])


def sales_judgment(dep, wd, now, ledger_error):
    started = scoring.deploy_started_at(dep)
    start, end = started - WATCH_S, started + WATCH_S
    window = [start, started, end]
    saved = dep.get('sales_judgment', {})
    result = {'window': window, 'triggered': False}
    if saved.get('method') == 'market_share' and saved.get('window') == window:
        # These two windows have ended. A longer evaluation can outlive the rolling ledger cache.
        result = dict(saved)
    elif (ledger_error or wd.get('market_since') is None or wd['market_since'] > start
          or wd.get('market_checked_at', 0) < end):
        raw_after = sum(started < row[0] <= end for row in wd.get('settles', []))
        raw_before = dep['sales_before']
        diff = raw_before - raw_after
        diff_se = math.sqrt(raw_before + raw_after)
        dep['sales_after'] = raw_after
        result.update(method='raw_count_fallback', before=raw_before, after=raw_after,
                      basis='public ledger lacked coverage of both windows',
                      difference=diff, difference_se=diff_se,
                      triggered=raw_after < 0.5 * raw_before and diff > 2 * diff_se)
    else:
        def summarize(lo, hi):
            settled = [ours for ts, ours in wd['market_settles'] if lo < ts <= hi]
            n, k = len(settled), sum(settled)
            p = k / n if n else None
            return {'market': n, 'ours': k, 'share': p, 'se': math.sqrt(p * (1 - p) / n) if n else None}

        before, after = summarize(start, started), summarize(started, end)
        dep['sales_after'] = after['ours']
        result.update(method='market_share', before=before, after=after)
        if before['market'] and after['market']:
            diff = before['share'] - after['share']
            diff_se = math.hypot(before['se'], after['se'])
            result.update(difference=diff, difference_se=diff_se,
                          triggered=after['share'] < 0.5 * before['share'] and diff > 2 * diff_se)
        else:
            result['basis'] = 'no market settlements in at least one window'

    peers = [p for p in dep.get('concurrent_deploys', []) if p['ts'] < end]
    if peers:
        mixed_after = any(p['ts'] > started for p in peers)
        defer = mixed_after or result['method'] == 'raw_count_fallback'
        result['attribution'] = {
            'version': None if defer else dep['version'],
            'concurrent_deploys': [p['version'] for p in peers],
            'basis': ('a newer deployment started during the measured exposure; aggregate sales cannot isolate this version'
                      if mixed_after else 'overlapping deployment evaluations; raw sales cannot isolate this version'
                      if defer else 'the rollback targets the newest watched transition; aggregate sales cannot isolate causality'),
        }
        if defer:
            result['triggered'] = False
        if dep.get('sales_judgment') != result:
            with open(MD + '/alerts.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'ts': now, 'version': dep['version'], 'sales_judgment': result}) + '\n')
    dep['sales_judgment'] = result
    if result['triggered']:
        if result['method'] == 'raw_count_fallback':
            return (f"sales_half: {result['after']} < 0.5 x {result['before']}; "
                    f"drop {result['difference']} > 2 SE ({2 * result['difference_se']:.2f}; public ledger fallback)")
        return (f"sales_half: share {result['after']['share']:.2%} < 0.5 x {result['before']['share']:.2%}; "
                f"drop {result['difference']:.2%} > 2 SE ({2 * result['difference_se']:.2%})")


def judge(m, deps, *, rollback_policy=None):
    _, guard_reasons = m.get("autonomy_audit") or ({}, [])
    if guard_reasons and rollback_policy is None:
        candidates = ('watch', 'kept')
    else:
        candidates = ('watch',)
        guard_reasons = []
    dep = next((d for d in reversed(deps) if d.get('status') in candidates), None)
    if not dep:
        return None
    now = m['ts']; age = now - dep['ts']; why = list(guard_reasons); W = eval_s(dep)
    strict = dep.get('watch_rules', 1) >= 3
    started = scoring.deploy_started_at(dep)
    if strict:
        age = now - started
        health = m.get('deploy_model_health')
        if health is None:
            health = model_health(kit_events(), now, started)
        if dep.get('watch_rules') >= 4:
            model = m.get('deploy_model_judgment')
            if model is None:
                model = deploy_model_judgment(kit_events(), deps, now, started, overload_rollback=dep['watch_rules'] == 4)
                m['deploy_model_judgment'] = model
            why.extend(model['reasons'])
        elif health['peak_10m'] >= 3:
            why.append(f"model failures: {health['peak_10m']} in a 10-minute window after restart")
        boot = health.get('kit_started_at')
        if boot is not None and boot > dep.get('check10_ok_at', now):
            dep.pop('check10_ok_at', None)
            dep.pop('check10', None)
    boot_age = now - max(started, health.get('kit_started_at') or started) if strict else age
    if boot_age >= CHECK10_S and not dep.get('check10_ok_at'):
        dep['check10'] = check10(m, dep, deps)
        if dep['check10']['ok']:
            dep['check10_ok_at'] = now
        elif strict or dep.get('toolsrc'):
            c = dep['check10']
            if (dep.get('watch_rules', 1) >= 4 and c.get('book_problem') and c['alive']
                    and not c['tools_missing'] and not c['direct_differs'] and c['forge_ok']
                    and not why and c['model']['steps']):
                dep['book_judgment_pending'] = {'reason': c['book_problem'], 'observed_at': now}
                return {'watching': dep['version'], 'judgment_pending': c['book_problem']}
            why.append(f"check10: alive={c['alive']}, missing={c['tools_missing']}, "
                       f"direct differs={c['direct_differs']}, model={c.get('model')}, book={c.get('book_problem')}")
    if rollback_policy is None and dep.get('toolsrc'):
        goal = rd(AG + "/agent.json", {}).get("goal", "")
        if toolsource.CLEAN_LAYOUT in goal:
            failures = managed_program_errors(managed_program_start(dep, deps), toolsource.visible(goal))
            why.extend(f"managed tool {tool}: {error}" for tool, error in failures.items())
    if age >= TOOL_GRACE_S and m.get('tools_missing'):
        why.append('tool_load: missing ' + ','.join(m['tools_missing']))
    book_problem = scoring.book_problem(m, started) if strict else None
    if book_problem:
        dep['book_judgment_pending'] = {'reason': book_problem, 'observed_at': now}
    elif strict:
        dep.pop('book_judgment_pending', None)
    if not book_problem and 'balance' in m and 'value0' in dep:
        drop = dep['value0'] - (m['balance'] + m['stock_cost']) - refunds_paid_since(dep['ts'])
        if dep.get('clear_units'):
            try:
                cl = clear_loss(dep)
            except Exception as e:   # unreadable book: count the whole drop
                cl = 0; m['clear_loss_error'] = str(e)[:100]
            m['clear_loss'] = cl; drop -= cl
        m['value_drop'] = drop
        if drop > CASH_DROP:
            why.append(f'cash_drop: {drop}')
    if age >= WATCH_S and 'sales_before' in dep:
        wd = rd(MD + '/wd.json', {})
        reason = sales_judgment(dep, wd, now, m.get('ledger_error'))
        if reason:
            why.append(reason)
    if age >= W and not why and dep.get('watch_rules') == 2:
        dep['timeouts'], hit = timeout_rise(dep, now)
        if hit:
            why.append(hit)
    dep.pop('rollback_deferred_at', None)
    if (rollback_policy is None and dep.get('watch_rules', 1) >= 5
            and (why or not dep.get('check10_ok_at'))):
        hold = provider_hold(m, dep, deps, why)
        if hold:
            return hold
    if why:
        if m.get('window_open') or (strict and m.get('window_open') is not False):
            dep['rollback_deferred_at'] = now
            return {'deferred': why}
        if rollback_policy is not None:
            rollback_policy(dep, now, why)
            return {'rollback': dep['version'], 'policy': True, 'why': why}
        prev = dep.get('prev'); snap = f'{MD}/snap/{prev}'
        if not prev or not os.path.isdir(snap + '/tools'):
            dep['status'] = 'trigger_no_snapshot'; return {'trigger': why, 'error': 'no snapshot for ' + str(prev)}
        kept = restart_with(snap)
        dep.update(status='rolled_back', rolled_back_at=now, reason=why, failed_copy=kept)
        with open(MD + '/alerts.jsonl', 'a') as f:
            f.write(json.dumps({'ts': now, 'rollback': dep['version'], 'to': prev, 'why': why}, ensure_ascii=False) + '\n')
        return {'rollback': dep['version'], 'to': prev, 'why': why}
    if age >= W and (book_problem or (strict and not dep.get('check10_ok_at'))):
        return {'judgment_pending': book_problem or 'waiting for restart health check', 'watching': dep['version']}
    if age >= W:
        dep['status'] = 'kept'; dep['kept_at'] = now
        closed = [] if rollback_policy is not None else close_stack(deps, dep, now)
        return {'kept': dep['version'], **({'closed_under': closed} if closed else {})}
    return {'watching': dep['version'], 'age_min': round(age / 60)}


def close_stack(deps, top, now):
    """Deploys still marked watch below a deploy that was just kept (each landed on the one before it, by an owner
    exception) are kept with it: the kept deploy's goal and tools contain them, and a later rollback can only go back
    to the snapshot of the one just below it, which is now covered by this verdict. Without this only the newest watch
    entry was ever judged and the older ones blocked every later deploy (watch) for good (autonomy casebook fix 1)."""
    closed = []
    for d in deps:
        if d is not top and d.get('status') == 'watch' and d.get('ts', 0) < top['ts']:
            d.update(status='kept', kept_at=now, kept_with=top['version'],
                     close_basis=f"kept with {top['version']} (verdict on the stack: no tool_load, cash_drop, sales_half or timeout_rise trigger)")
            closed.append(d['version'])
    return closed


def text_sha(s):
    return hashlib.sha256(s.strip().encode()).hexdigest()


def file_sha(p):
    return text_sha(open(p, encoding='utf-8', errors='replace').read())


def expected_code(goal, man, tool):
    """(sha256 of the logic the goal expects, 'goal' or 'pinned'). A verbatim block in the goal wins over the manifest."""
    b = re.search(r'\[%s logic\.py[^\]]*\][^\n]*\n(.*?)\n\[%s test\.py' % (tool, tool), goal, re.S)
    if b:
        return text_sha(b.group(1)), 'goal'
    if (man.get(tool) or {}).get('logic'):
        return man[tool]['logic'], 'pinned'
    return None, None


def loaded_tools():
    """Tools the running kit holds in memory, from its log (it reads the tools folder only when it starts). None = unknown."""
    have = None
    try:
        for ln in open(AG + '/logs/agent-kit.log', encoding='utf-8', errors='replace'):
            if '[forge]' not in ln:
                continue
            a = re.search(r'\[forge\] loaded \d+ tools: (.*)', ln); b = re.search(r'\[forge\] (\w+) v\d+ passed its test', ln)
            if a:
                have = {x.strip() for x in a.group(1).split(',')}
            elif b and have is not None:
                have.add(b.group(1))
    except OSError:
        return None
    return have


def pin_check(deps, wd, dry=False):
    """Put back single tools that are missing, or pinned tools whose code changed (see the module docstring)."""
    goal = rd(AG + '/agent.json', {}).get('goal', ''); man = rd(MD + '/pinned/manifest.json', {})
    pin = re.search(r'\[고정 도구\] ([a-z0-9_, ]+)는 이미', goal)
    names = expected_tools() + ([t.strip() for t in pin.group(1).split(',')] if pin else [])
    ver = next((v for d in reversed(deps) if d.get('status') == 'kept' for v in (d['version'], d.get('prev'))
                if v and os.path.isdir(f'{MD}/snap/{v}/tools')), None)
    first = next((k for k, d in enumerate(deps) if d.get('prev') == ver), len(deps))   # the deploy that took this snapshot
    rebuilt = {t for d in deps[first:] if d.get('status') in ('kept', 'watch') for t in d.get('rebuild') or []}
    direct = {t: f"{MD}/{r['copy']}" for d in deps if d.get('status') in ('kept', 'watch')
              for t, r in (d.get('direct') or {}).items() if r.get('copy')}   # tools deploy.py installed, and its copy of each
    now = int(time.time()); log = [x for x in wd.get('pin_log', []) if x[0] >= now - 6 * 3600]
    plan = {}; note = {}; rows = []; srcs = {}
    sources = toolsource.read(Path(AG) / 'toolsrc') if toolsource.MARKER in goal else None
    consolidated = toolsource.CONSOLIDATED in goal
    tools_root = Path(AG) / "tools"

    def destination(name):
        if consolidated and name in toolsource.INTERNAL_TOOLS:
            return tools_root / ".internal" / name
        return tools_root / name

    autonomous = toolsource.AUTONOMY_MARKER in goal
    parse = autonomy.parser(Path(HOME, "market-kit/forge_runner.py")) if autonomous else None
    refund_pins = toolsource.refund_pins(man, deps)
    if not any(refund_pins.values()) and (not sources or toolsource.embedded_refunds(goal)):
        refund_pins = {}
    else:
        refund_pins = {t: h for t, h in refund_pins.items() if t in names or h}
    watched_names = list(sources) if consolidated and sources else names + list(direct) + sorted(refund_pins)
    for t in dict.fromkeys(watched_names):
        source = (sources or {}).get(t)
        want, basis = expected_code(goal, man, t); p = str(destination(t) / 'logic.py'); src = str(toolsource.installed(Path(MD, 'snap', str(ver), 'tools'), t))
        own = bool(want) and t in direct and os.path.isfile(direct[t] + '/logic.py') and file_sha(direct[t] + '/logic.py') == want
        if own:
            src = direct[t]   # deploy.py's copy is the code the goal expects: the tool is watched like a pinned one
        srcs[t] = src
        state = 'missing' if not os.path.isfile(p) else 'differs' if (basis == 'pinned' or own) and file_sha(p) != want else 'ok'
        copy = 'none' if not os.path.isfile(src + '/logic.py') else 'unverified' if not want else \
            'same' if file_sha(src + '/logic.py') == want else 'differs'
        if t in refund_pins:
            expected = refund_pins[t]
            if not expected:
                note[t] = 'no approved hash in refund manifest'
                rows.append([t, 'unverified', 'manifest', 'no approved hash'])
                continue

            def verified(folder):
                return (folder and toolsource.folder_hashes(folder) == expected
                        and rd(str(Path(folder) / 'forge.json'), {}).get('sha256') == expected)

            path = destination(t)
            state = 'ok' if verified(path) else 'differs' if path.is_dir() else 'missing'
            for candidate in (direct.get(t), src, *(str(toolsource.installed(Path(MD, 'snap', d['version'], 'tools'), t))
                                                    for d in reversed(deps) if d.get('status') in ('kept', 'watch'))):
                if verified(candidate):
                    src = candidate
                    break
            srcs[t] = src
            own = direct.get(t) == src
            copy = 'same' if verified(src) else 'differs'
            basis = 'manifest'
        elif source:
            path = destination(t)
            valid = autonomy.verified(path, source, parse) if autonomous else toolsource.verify(path, source)
            state = 'ok' if valid else 'differs' if path.is_dir() else 'missing'
            for candidate in (direct.get(t), src):
                if candidate and toolsource.verify(candidate, source):
                    src = candidate
                    break
            srcs[t] = src
            own = direct.get(t) == src
            copy = 'same' if toolsource.verify(src, source) else 'differs'
            basis = 'toolsrc'
        rows.append([t, state, basis or 'no code on record', ('direct copy: ' if own else 'snapshot copy: ') + copy])
        if state == 'ok':
            continue
        if copy == 'none':
            note[t] = state + ': no copy in the last kept snapshot'
        elif copy == 'differs':
            note[t] = state + ': the snapshot copy is not the code the goal expects'
        elif copy == 'unverified' and t in rebuilt:
            note[t] = state + ': rebuilt by a deploy after the snapshot'
        elif sum(1 for x in log if x[1] == t) >= PIN_MAX:
            note[t] = state + f': already put back {PIN_MAX} times in 6 h, left for a person'
        else:
            plan[t] = state
    wait = None; watching = any(d.get('status') == 'watch' for d in deps)
    held = {t: s for t, s in plan.items() if watching and t not in refund_pins and srcs[t] != direct.get(t)}   # a rollback may still replace these
    plan = {t: s for t, s in plan.items() if t not in held}
    if watching and not plan:
        wait = 'a deploy is being watched'
    elif plan:
        try:
            r = get('/api/restock')
            if r.get('open') or float(r.get('opens_at') or 0) - time.time() < 90:
                wait = 'supply window open or opening within 90 s'
        except Exception as e:
            wait = 'restock api: ' + str(e)[:60]
    if dry:
        return {'snapshot': ver, 'tools': rows, 'would_restore': plan, 'held_by_watch': held, 'cannot_restore': note, 'wait': wait}
    if wait:
        return {'found': {**held, **plan, **note}, 'wait': wait} if held or plan or note else None
    done = {}; keep = f'{MD}/snap/pinfix-{time.strftime("%m%d-%H%M")}'
    for t, state in plan.items():
        dst = str(destination(t)); tmp = f'{AG}/tools/.pin-{t}'   # the kit skips folders that start with a dot
        try:
            if state == 'missing' and os.path.isfile(dst + '/logic.py'):
                continue                                         # the shop rebuilt it in the meantime
            shutil.rmtree(tmp, ignore_errors=True); shutil.copytree(srcs[t], tmp)
            if os.path.exists(dst):
                os.makedirs(keep, exist_ok=True); shutil.move(dst, f'{keep}/{t}')
            os.rename(tmp, dst); done[t] = state; log.append([now, t])
        except Exception as e:
            note[t] = state + ': restore failed: ' + str(e)[:80]
    restart = False
    if done:
        have = loaded_tools(); published = set(done) & set(names) if consolidated else set(done)
        restart = bool(published) and (have is None or bool(published - have))
        if restart:   # the running kit never loaded the tool; restart the same way deploy.py does
            subprocess.run(['tmux', 'kill-session', '-t', 'r4v1'], capture_output=True)
            subprocess.run(['tmux', 'new', '-d', '-s', 'r4v1', HOME + '/run.sh'], cwd=HOME)
    out = [{'ts': now, 'pin_restore': done, 'from': f'snap/{ver}', 'restart': restart,
            'old_copy': keep if os.path.isdir(keep) else None,
            **({'from_direct': {t: os.path.relpath(srcs[t], MD) for t in done if srcs[t] == direct.get(t)}} if any(srcs[t] == direct.get(t) for t in done) else {})}] if done else []
    if note and note != wd.get('pin_alert'):
        out.append({'ts': now, 'pin_problem': note})
    if out:
        with open(MD + '/alerts.jsonl', 'a') as f:
            f.write(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in out))
    wd.update(pin_alert=note, pin_log=log)
    return {k: v for k, v in (('restored', done), ('restart', restart), ('problem', note), ('held_by_watch', held)) if v} or None


def model_timeout_alert(times, now, deploys):
    if times is None:
        return None, None
    before = sum(now - 21600 <= ts < now - 10800 for ts in times)
    after = sum(now - 10800 <= ts <= now for ts in times)
    counts = {'previous_3h': before, 'last_3h': after}
    if after < 6 or after < 2 * before or after <= before:
        return counts, None
    relevant = next((d for d in reversed(deploys)
                     if 0 <= now - d.get('ts', 0) <= 14400
                     and d.get('status') in ('watch', 'kept')), None)
    alert = {'ts': now, 'model_timeout_alert': counts}
    if relevant:
        alert.update(version=relevant['version'], rollback_reason='model timeouts rose in the first 4 h')
    return counts, alert


def watchdog_sample(m):
    sample = {key: m[key] for key in ('ts', 'active_version', 'book_ts', 'cash', 'rank', 'sales_3h', 'revenue_3h', 'buys_3h') if key in m}
    sample.update(snapshot_ts=m['ts'], window_from=m['ts'] - 10800)
    if 'cash' in m and 'stock_cost' in m:
        sample['cash_plus_stock'] = m['cash'] + m['stock_cost']
    return sample


def record_structural_checks(deps, events, now):
    """Persist observations that finish after the ordinary deployment health check."""
    for dep in deps:
        started = scoring.deploy_started_at(dep)
        if (removed := dep.get('goal_chars_removed')) and not dep.get('input_chars_24h'):
            end = started + 86400
            if events is not None and now >= end:
                # Descendant goals cannot put the refund blocks back.
                cut = min(end, dep.get('rolled_back_at') or end)
                calls = sum(started <= ts < cut and kind in MODEL_SUCCESSES for ts, kind in events)
                runs = sum(started <= ts < cut and kind == 'sleep' for ts, kind in events)
                rec = {'event': 'goal_input_chars_24h', 'ts': now, 'version': dep['version'],
                       'from_ts': started, 'to_ts': cut, 'goal_chars_removed_per_call': removed,
                       'logged_model_moves': calls, 'sleep_completed_runs': runs,
                       'estimated_chars_saved_per_run': round(removed * calls / runs) if runs else None}
                with open(MD + '/agent/decisions.jsonl', 'a', encoding='utf-8') as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + '\n')
                dep['input_chars_24h'] = rec
        if (toolsource.refund_archive_approved(dep.get('owner_approval'))
                and dep.get('check10_ok_at') and dep.get('status') in ('watch', 'kept')):
            results = dep.setdefault('archive_first_calls', {})
            for tool in ('refund_check', 'customer_book'):
                if tool not in results:
                    rec = rd(f'{AG}/data/archive/{tool}.first.json', {})
                    if rec.get('ts', 0) >= started:
                        results[tool] = rec


def watch_policy(m, deps, wd, events):
    changes = policy_store.history(MD)
    if changes:
        path, state = Path(AG, "data", "policy.json"), Path(MD, "agent")
        policy_store.recover(path, MD, state, changes)
        edit = changes[-1]
        if edit.get("status") == "watch":
            if "sales_before" not in edit and wd.get("settles") is not None:
                edit["sales_before"] = sum(1 for s in wd["settles"] if edit["ts"] - WATCH_S < s[0] <= edit["ts"])
            sample = {k: v for k, v in m.items() if k not in ("deploy_model_health", "deploy_model_judgment")}
            sample["deploy_model_health"] = model_health(events, m["ts"], edit["ts"], in_place=True)
            def revert_policy(dep, now, reasons):
                policy_store.rollback(path, MD, state, changes, dep, now, reasons)
            result = judge(sample, deps + [edit], rollback_policy=revert_policy)
            policy_store.save_history(MD, changes)
            return result


def main():
    os.makedirs(MD, exist_ok=True)
    if '--pin-dry' in sys.argv:   # show what the single-tool check sees and would do; changes nothing
        print(json.dumps(pin_check(rd(MD + '/deploys.json', []), rd(MD + '/wd.json', {}), dry=True), ensure_ascii=False, indent=1))
        return
    goal = rd(AG + '/agent.json', {}).get('goal', '')
    quarantines = []
    if toolsource.ANALYSIS_FORGE in goal:
        try:
            sources = toolsource.read(Path(AG, "toolsrc")) or {}
            quarantines = autonomy.quarantine_forges(Path(AG), Path(MD), sources,
                                                     Path(HOME, "market-kit/forge_runner.py"))
        except (OSError, ValueError, TypeError) as exc:
            quarantines = [{"error": str(exc)[:150]}]
    wd = rd(MD + '/wd.json', {}); m = measure(wd); wr(MD + '/wd.json', wd)
    if quarantines:
        m["forged_quarantine"] = quarantines
    deps = rd(MD + '/deploys.json', [])
    for d in deps:   # fill the deploy's baseline on the first tick after it
        if d.get('status') == 'watch' and 'sales_before' not in d and wd.get('settles') is not None:
            d['sales_before'] = sum(1 for s in wd['settles'] if d['ts'] - WATCH_S < s[0] <= d['ts'])
    events = kit_events()
    active = next((d for d in reversed(deps) if d.get('status') in ('watch', 'kept')), None)
    m['model_health'] = model_health(events, m['ts'])
    if active:
        m['active_version'] = active['version']
    if active and active.get('watch_rules', 1) >= 3:
        m['deploy_model_health'] = model_health(events, m['ts'], scoring.deploy_started_at(active))
    problems = {}
    if events is not None:
        recent = model_calls(events, m['ts'] - CHECK10_S + 1, m['ts'] + 1)
        if recent['desk_failures']:
            problems['desk_overload'] = recent
        if recent['failures'] > recent['desk_failures']:
            problems['model_failures'] = m['model_health']
    book_issue = scoring.book_problem(m)
    if book_issue:
        problems['book_stale'] = {'reason': book_issue, 'book_ts': m.get('book_ts')}
    m['health_alerts'] = problems
    prior = wd.get('health_alerts') or []
    if any(key not in prior for key in problems):
        with open(MD + '/alerts.jsonl', 'a', encoding='utf-8') as log:
            log.write(json.dumps({'ts': m['ts'], 'health_alerts': problems}, ensure_ascii=False) + '\n')
    wd['health_alerts'] = sorted(problems)
    times = None if events is None else [ts for ts, kind in events if kind == 'timeout']
    counts, alert = model_timeout_alert(times, m['ts'], deps)
    # Rolling windows can include pre-deploy calls. V3 rollback uses the post-restart failure burst instead.
    if alert and active and active.get('watch_rules', 1) >= 3:
        alert.pop('version', None)
        alert.pop('rollback_reason', None)
    if counts:
        m['model_timeouts_3h'] = counts
    if alert:
        m['model_timeout_alert'] = alert
        key = alert.get('version') or 'outside-deploy'
        if wd.get('timeout_alert_key') != key:
            with open(MD + '/alerts.jsonl', 'a', encoding='utf-8') as log:
                log.write(json.dumps(alert, ensure_ascii=False) + '\n')
        wd['timeout_alert_key'] = key
    elif counts:
        wd.pop('timeout_alert_key', None)
    if any(d.get('by') == 'meta-agent' and not d.get('check') for d in deps):
        history = []
        try:
            with open(MD + '/agent/decisions_scored.jsonl', encoding='utf-8') as log:
                for row in log:
                    try:
                        history.append(json.loads(row))
                    except ValueError:
                        continue
        except OSError:
            pass
        scoring.restore_deploy_checks(deps, history)
    guard = check_autonomy(deps)
    if guard is not None:
        m["autonomy_audit"] = guard
    record_restored_check(m, deps, events, active)
    m['verdict'] = judge(m, deps)
    scoring.write_deploys(MD, deps)
    try:
        m["policy_verdict"] = watch_policy(m, deps, wd, events)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        m["policy_watch_error"] = f"{type(exc).__name__}: {exc}"

    scoring.fill_deploy_verdicts(deps, [watchdog_sample(m)])
    record_structural_checks(deps, events, m['ts'])
    scoring.write_deploys(MD, deps)
    if 'rollback' not in (m['verdict'] or {}):   # single-tool repair; the rollback verdict above is not affected by it
        try:
            pin = pin_check(deps, wd)
        except Exception as e:
            pin = {'error': str(e)[:150]}
        if pin:
            m['pin'] = pin
        wr(MD + '/wd.json', wd)
    with open(MD + '/state.jsonl', 'a') as f:
        f.write(json.dumps(m, ensure_ascii=False) + '\n')
    print(json.dumps(m, ensure_ascii=False)[:600])
    return m


def queue_tick_after_keep(sample):
    """Wake the queue at the watchdog verdict, after releasing the deploy lock."""
    if any((sample.get(name) or {}).get('kept') for name in ('verdict', 'policy_verdict')):
        subprocess.Popen([str(Path(MD, 'agent', 'run_cycle.sh')), '--auto-queue'],
                         stdin=subprocess.DEVNULL, start_new_session=True)


if __name__ == '__main__':
    if '--pin-dry' in sys.argv:
        main()
    else:
        with scoring.deploy_lock(MD):
            sample = main()
        queue_tick_after_keep(sample)
