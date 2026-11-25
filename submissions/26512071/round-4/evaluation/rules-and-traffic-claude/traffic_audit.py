"""Read-only traffic + paid-settlement audit -> TRAFFIC.json.
Inbound A2A tasks come from ops-memory official_handler_call rows (mode=ro), joined by scope.
Own probes are excluded by exact server task ID; text rules cover only explicit diagnostic markers."""
import collections, datetime, json, re, sqlite3, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE)]
import ops_memory, probe_ids, ledger_view

AI_ACTIVE_AT = 1795609933.9971
KST = datetime.timezone(datetime.timedelta(hours=9))
# Unconditional non-purchase markers only; '조건이 맞지 않으면 구매하지 않을게요' is a real conditional buyer.
DIAG = re.compile(r'^\s*\[진단|(?i:do not issue checkout)|구매\s*아님|비구매|구매하지 않습니다|결제하지 마세요|결제 안함|지금은 사지 않')
BATCH_SECONDS = 3  # same-second probe batteries: an unmarked ask fired with a marked one
MERCHANT = re.compile(r'가게를 하는|상점입니다.*(구매 문의가 아니|인터뷰)|구매 문의가 아니')


def kst(t): return datetime.datetime.fromtimestamp(t, KST).isoformat(timespec='seconds')


def main(ledger_path, out_path):
    mem = ops_memory.OpsMemory(str(ROOT), read_only=True)
    probes = probe_ids.probe_task_ids()
    probe_scope = {mem.task_scope(u): (u, f) for u, f in probes.items()}
    db = sqlite3.connect(f'file:{ROOT/"memory/ops_memory.sqlite3"}?mode=ro', uri=True)
    rows = db.execute("SELECT observed_at, scope, kind, payload FROM evidence WHERE source='official_handler_call' "
                      "ORDER BY observed_at").fetchall()
    head = db.execute('SELECT max(seq), max(observed_at) FROM evidence').fetchone()
    tasks = collections.OrderedDict()
    for t, scope, kind, payload in rows:
        p = json.loads(payload)
        task = tasks.setdefault(scope, dict(scope=scope, first_at=t, asks=[], replies=[]))
        if kind == 'utterance':
            task['asks'].append(dict(at=kst(t), tool=p.get('tool'), sender=p.get('sender'), text=p.get('text', '')))
        elif kind == 'handler_outcome':
            task['replies'].append(dict(at=kst(t), outcome=p.get('outcome'), state=p.get('state'),
                                        desk=(p.get('data') or {}).get('desk'), text=p.get('text') or p.get('error')))
    for task in tasks.values():
        first = task['asks'][0]['text'] if task['asks'] else ''
        if task['scope'] in probe_scope:
            task['class'], task['evidence'] = 'own_probe', 'exact_task_id:' + probe_scope[task['scope']][1]
        elif any(DIAG.search(a['text']) for a in task['asks']):
            task['class'], task['evidence'] = 'own_diagnostic', 'explicit_non_purchase_or_diagnostic_marker'
        elif MERCHANT.search(first):
            task['class'], task['evidence'] = 'merchant_interview', 'self_described_other_merchant_not_purchase'
        else:
            task['class'], task['evidence'] = 'customer_opportunity', 'unexcluded_inbound_task'
    marked = [t['first_at'] for t in tasks.values() if t['class'] in ('own_diagnostic', 'own_probe')]
    for task in tasks.values():
        if task['class'] == 'customer_opportunity' and any(abs(task['first_at'] - m) <= BATCH_SECONDS for m in marked):
            task['class'], task['evidence'] = 'own_diagnostic', 'inferred_batch_within_3s_of_marked_probe'
    for task in tasks.values():
        task['cohort'] = 'after_ai_desk' if task['first_at'] >= AI_ACTIVE_AT else 'before_ai_desk'
        task['first_at_kst'] = kst(task['first_at'])
    count = lambda c, k: sum(t['class'] == k and t['cohort'] == c for t in tasks.values())
    cohorts = {c: {k: count(c, k) for k in ('customer_opportunity', 'merchant_interview', 'own_diagnostic', 'own_probe')}
               for c in ('before_ai_desk', 'after_ai_desk')}
    real = [t for t in tasks.values() if t['class'] == 'customer_opportunity']
    ledger = [json.loads(l) for l in open(ledger_path, encoding='utf-8')]
    own = ledger_view.own_settlements(ledger, 'kimchyoungman')
    aliases = set(own['aliases'])
    all_sealed = [ledger_view.view(e) for e in ledger if isinstance((e.get('data') or {}).get('sealed'), str)]
    orders = [e for e in ledger if e['kind'] in ('order', 'expire') and (e.get('data') or {}).get('shop') in aliases]
    result = dict(
        generated_at=kst(datetime.datetime.now().timestamp()),
        source=dict(ops_memory='memory/ops_memory.sqlite3 mode=ro', ops_memory_head_seq=head[0],
                    ops_memory_last_observed=kst(head[1]), handler_rows=len(rows),
                    probe_task_ids_matched=sorted(v[0] for k, v in probe_scope.items() if k in tasks),
                    probe_files=sorted(set(probes.values()))),
        ai_desk_active_at=kst(AI_ACTIVE_AT),
        unit='inbound A2A tasks (server task scope), not people; sender identity unverified and not stored',
        unique_tasks=len(tasks), cohorts=cohorts, unique_households='unknown (sender_identity not stored)',
        latest_real_customer=dict(scope=real[-1]['scope'], at=real[-1]['first_at_kst'], asks=real[-1]['asks'],
                                  replies=real[-1]['replies']) if real else None,
        latest_merchant_interview=next(({'at': t['first_at_kst'], 'scope': t['scope']} for t in reversed(tasks.values())
                                        if t['class'] == 'merchant_interview'), None),
        forum_posts_counted_as_inbound=False,
        paid=dict(ledger_head_seq=ledger[-1]['seq'], ledger_head_hash=ledger[-1]['hash'], ledger_head_at=kst(ledger[-1]['ts']),
                  ledger_contiguous=[e['seq'] for e in ledger] == list(range(1, len(ledger) + 1)),
                  market_sealed_entries=len(all_sealed),
                  market_sealed_unexpected_shape=sum(v['shape'] != 'sealed' for v in all_sealed),
                  own_orders_or_expires=[dict(seq=e['seq'], kind=e['kind'], at=kst(e['ts'])) for e in orders],
                  **{k: v for k, v in own.items()}),
        tasks=list(tasks.values()),
    )
    Path(out_path).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('unique_tasks', 'cohorts')}, ensure_ascii=False))
    print(json.dumps({k: v for k, v in result['paid'].items() if k != 'entries'}, ensure_ascii=False))


if __name__ == '__main__':
    main(*sys.argv[1:3])
