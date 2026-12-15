import sys
p = sys.argv[1]; s = open(p, encoding='utf-8').read()


def rep(a, b):
    global s
    assert s.count(a) == 1, (a[:70], s.count(a))
    s = s.replace(a, b)


rep('import importlib.util\nimport json\n', 'import importlib.util\nimport json\nimport math\n')
rep("NON_CUSTOMER_CHANNELS = {'operator', 'diagnostic', 'diagnostics', 'system', 'probe'}\n",
    "NON_CUSTOMER_CHANNELS = {'operator', 'diagnostic', 'diagnostics', 'system', 'probe'}\n"
    "# Positive allowlist: only channels whose rows carry actual customer transport provenance. 'human' is EXCLUDED: live\n"
    "# OWNER RECURRING scheduler instructions arrive as channel=human and memory keeps no trustworthy sender (no text guessing).\n"
    "CUSTOMER_CHANNELS = {'a2a_handler', 'a2a', 'miniapp'}\n"
    "EXCLUDED_KINDS = {'model_hypothesis', 'handler_outcome', 'reply'}\n"
    "STALE_S = 86400\n")
rep("DM_KEYS = {'obs', 'sku', 'grade', 'max_credits', 'min_life_s'}\n",
    "DM_KEYS = {'obs', 'sku', 'grade', 'max_credits', 'min_life_s'}\n"
    "Q_KEYS = {'authenticated', 'quote_id', 'sku', 'grade', 'credits', 'quoted_at', 'quote_expires_at', 'expires_at'}\n"
    "UNIT_KEYS = {'sku', 'unit'}\n"
    "TRUNC_SUFFIXES = ('...[truncated]', '…', '...')\n\n\n"
    "def _fin(x):\n    return type(x) in (int, float) and math.isfinite(x)\n")
rep("text.endswith(('…', '...'))", "text.endswith(TRUNC_SUFFIXES)")
rep('''def memory_observations(root, memory=None, probes=None):
    """Verified read-only OpsMemory rows -> raw customer utterances (handler/event deduplicated)."""''',
    '''def memory_observations(root, memory=None, probes=None, now=None, stats=None):
    """Verified read-only OpsMemory rows -> raw customer utterances (handler/event deduplicated). Only allowlisted
    customer channels; human/unknown channels, model hypotheses and future-dated rows are excluded and COUNTED."""
    now = time.time() if now is None else now
    stats = {} if stats is None else stats
    for k in ('excluded_ambiguous_human', 'excluded_unknown_channel', 'excluded_kind', 'excluded_future_time'):
        stats.setdefault(k, 0)''')
rep("""        if (r.get('source') not in SOURCES or r.get('kind') in ('handler_outcome', 'reply')
                or not isinstance(p, dict) or 'text' not in p):
            continue
        ch = str(p.get('channel') or '')
        if ch.lower() in NON_CUSTOMER_CHANNELS or r.get('scope') in skip:
            continue""", """        if r.get('source') not in SOURCES or not isinstance(p, dict) or 'text' not in p:
            continue
        if r.get('kind') in EXCLUDED_KINDS:
            stats['excluded_kind'] += r.get('kind') not in ('handler_outcome', 'reply')
            continue
        ch = str(p.get('channel') or '')
        if ch not in CUSTOMER_CHANNELS:
            stats['excluded_ambiguous_human' if ch.lower() == 'human' else 'excluded_unknown_channel'] += 1
            continue
        if r.get('scope') in skip:
            continue
        at = r.get('event_at') or r.get('observed_at')
        if not _fin(at) or at > now:
            stats['excluded_future_time'] += 1
            continue""")
rep("""        seen.add(key)
        at = r.get('event_at') or r.get('observed_at')
""", "        seen.add(key)\n")
rep("""    out = []
    for b in d['buyers']:
        if not isinstance(b, dict) or str(b.get('author', '')).lower() in OWN_AUTHORS:
            continue
""", """    out, future = [], 0
    for b in d['buyers']:
        if not isinstance(b, dict) or str(b.get('author', '')).lower() in OWN_AUTHORS:
            continue
        if not _fin(b.get('ts')) or b['ts'] > now:
            future += 1
            continue
""")
rep("""    status = {'cache_age_s': int(now - p.stat().st_mtime), 'cached_buyers': len(d['buyers']),
              'coverage': 'capped_snapshot_not_full_forum', 'omitted_from_forum': 'unknown'}""",
    """    base = d.get('baseline') if isinstance(d.get('baseline'), dict) else {}
    newest = max((o['at'] for o in out), default=None)
    status = {'file_mtime_age_s': int(now - p.stat().st_mtime), 'mtime_is_not_observation_time': True,
              'baseline_ts_utc': _iso(base.get('ts')) if _fin(base.get('ts')) else None,
              'newest_post_age_s': int(now - newest) if newest is not None else None,
              'stale': newest is None or now - newest > STALE_S, 'excluded_future_or_untimed': future,
              'cached_buyers': len(d['buyers']), 'coverage': 'capped_snapshot_not_full_forum',
              'omitted_from_forum': 'unknown'}""")
rep("""        m = memory_observations(root, memory, probes)
        obs += m
        sources['ops_memory'] = {'state': 'ok', 'rows': len(m)}""",
    """        st = {}
        m = memory_observations(root, memory, probes, now, st)
        obs += m
        sources['ops_memory'] = dict(st, state='ok', rows=len(m))""")
rep("""'another SKU; abstaining is valid; at most qty 1. Historical sales are exact SKU+grade PAST facts, not '
                'current asks. The current inventory and a fresh actual quote are still required. Omitted/unavailable '""",
    """'another SKU; abstaining is valid; at most qty 1. Strong actionable demand or abstain; no forced buy. '
                'Historical sales are exact SKU+grade PAST facts, not current asks; other SKU or grade is NOT current '
                'SKU selling price or comparable; get fresh market price; no substitute. Current inventory and a fresh '
                'authenticated quote bound to the same quote_id are required; that binding does not exist yet, so every '
                'demand execute is currently held. Omitted/unavailable '""")
rep("""'on an exact approved-SKU match incl. stated budget/grade/life; No substitute SKU; else no call. '""",
    """'on strong actionable exact approved-SKU match incl. budget/grade/life, else abstain; no forced buy; No substitute SKU. '""")
i = s.index('# ---------------------------------------------------------------- reject-only validator')
s = s[:i] + open(sys.argv[2], encoding='utf-8').read()
open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched')
