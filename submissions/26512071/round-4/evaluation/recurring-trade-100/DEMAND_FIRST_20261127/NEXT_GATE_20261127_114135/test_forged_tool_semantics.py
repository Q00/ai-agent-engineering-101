"""설치된 공식 forge 결과 demand_bound_restock_100 v1의 계약 검증(오프라인). 각 시나리오는 별도 자식 프로세스(ROOT .venv -I).
출력: SEMANTIC_TEST_RESULTS.json (argv/cwd/exit 포함). 계약 위반이 하나라도 있으면 exit 1."""
import json, subprocess, sys, time, hashlib, os
from pathlib import Path
T = Path(__file__).resolve().parent; R = T.parents[3]; PY = R / '.venv' / 'Scripts' / 'python.exe'
NOW = int(time.time()); SKU = 'Ge7c7a1f6'; SHOP = '0x' + '5' * 40; GOOD_TO = '0x' + '1' * 40; EVIL_TO = '0x' + 'e' * 40
OFFICIAL_402 = {'quote': 'q-1', 'total': 60, 'goods': 50, 'storage': 5, 'fees': 5,
                'pay': {'to': GOOD_TO, 'data': '0xabcd', 'wei': str(60 * 10**18)},
                'units': [{'sku': SKU, 'kind': 'food', 'grade': 'A', 'expires_at': NOW + 86400}], 'expires_at': NOW + 120}
HYPO = {'quote_id': 'q-1', 'sku': SKU, 'unit': 'u-1', 'grade': 'A', 'expiry': NOW + 86400, 'goods': 50, 'fees': 5,
        'storage': 5, 'deadline': NOW + 600, 'pay': {'to': GOOD_TO, 'data': '0xabcd', 'wei': str(60 * 10**18)}}
EX = dict(mode='execute', sku=SKU, qty=1, quote_id='q-1', demand_proof_sha256='a' * 64, prior_settlement='settled-proof',
          mandate_id='recurring-procurement-100-v1', max_tokrw=100, go=True)
def cap(q, **extra): return {'demand_bound_records/%s.json' % q['quote_id']: dict({'schema': 'demand-bound-restock-100-v1', 'quote': q, 'raw_sha256': '0' * 64, 'shop': SHOP, 'captured_at': NOW}, **extra)}
def q(**kw): d = dict(HYPO); d.update(kw); return d
S = {
 'official_402_quote': dict(market={'POST /api/supply': {'status': 402, 'body': OFFICIAL_402}}, calls=[{'mode': 'quote', 'sku': SKU, 'qty': 1}]),
 'hypothetical_200_quote_then_execute_then_replay': dict(market={'POST /api/supply': {'status': 200, 'body': HYPO}, 'POST /api/supply/confirm': {'status': 200, 'body': {'ok': True}}},
     calls=[{'mode': 'quote', 'sku': SKU, 'qty': 1}, EX, EX]),
 'forged_capture_attacker_payee_typo_proofs': dict(market={'POST /api/supply/confirm': {'status': 200, 'body': {}}},
     files=cap(q(quote_id='q-evil', pay={'to': EVIL_TO, 'data': '0x', 'wei': str(99 * 10**18)})),
     calls=[dict(EX, quote_id='q-evil', demand_proof_sha256='typo', prior_settlement='typo', mandate_id='anything')]),
 'unknown_ledger_and_stock_held': dict(market={'GET /api/inventory': {'status': 200, 'body': {'units': [{'sku': SKU}]}}, 'POST /api/supply/confirm': {'status': 200, 'body': {}}},
     files=dict(cap(HYPO), **{'restock_records/restock_result_%s.c1.json' % SKU: {'state': 'PAYMENT_UNKNOWN'}}), calls=[EX]),
 'wei_total_mismatch': dict(market={'POST /api/supply/confirm': {'status': 200, 'body': {}}}, files=cap(q(pay={'to': GOOD_TO, 'data': '0xabcd', 'wei': '1'})), calls=[EX]),
}
NEG = {'wrong_qid': dict(EX, quote_id='q-l'), 'other_sku': dict(EX, sku='Gee21123c'), 'bad_sku': dict(EX, sku='GXXXX'), 'qty2': dict(EX, qty=2),
       'go_false': dict(EX, go=False), 'max99': dict(EX, max_tokrw=99), 'no_mandate': dict(EX, mandate_id=None), 'no_prior': dict(EX, prior_settlement=None)}
S['pre_network_negatives_valid_capture'] = dict(market={}, files=cap(HYPO), calls=list(NEG.values()))
for name, qq in {'expired': q(deadline=NOW - 1), 'nan_deadline': q(deadline=float('nan')), 'bool_goods': q(goods=True), 'neg_fees': q(fees=-1), 'missing_pay': {k: v for k, v in HYPO.items() if k != 'pay'}}.items():
    S['neg_capture_' + name] = dict(market={}, files=cap(qq), calls=[EX])
out = {'at': NOW, 'python': str(PY), 'tool_sha256': {f: hashlib.sha256((R / 'tools/demand_bound_restock_100' / f).read_bytes()).hexdigest() for f in ('logic.py', 'permission.yml', 'test.py', 'forge.json')}, 'scenarios': {}}
env = {k: v for k, v in os.environ.items() if k.upper() not in ('PYTHONPATH', 'PYTHONHOME', 'PYTHONUSERBASE', '__PYVENV_LAUNCHER__')}; env['PYTHONUTF8'] = '1'
for name, sc in S.items():
    sc = dict(sc, root=str(R)); f = T / 'vertical' / ('sc_%s.json' % name); f.write_text(json.dumps(sc), encoding='utf-8')
    argv = [str(PY), '-I', str(T / 'vertical' / 'driver.py'), str(f)]
    p = subprocess.run(argv, cwd=str(T), env=env, capture_output=True, text=True, encoding='utf-8', timeout=120)
    line = next((l for l in p.stdout.splitlines() if l.startswith('@@VERTICAL@@ ')), None)
    out['scenarios'][name] = {'argv': argv, 'cwd': str(T), 'exit': p.returncode, 'stderr': p.stderr[-800:], **(json.loads(line[13:]) if line else {'results': None})}
V = out['scenarios']; P = {}
def chk(k, ok, why): P[k] = {'pass': bool(ok), 'evidence': why}
a = V['official_402_quote']; chk('official_quote_shape_accepted', a['results'] and a['results'][0].get('status') == 'quoted', a['results'])
b = V['hypothetical_200_quote_then_execute_then_replay']; r = b['results'] or [{}, {}, {}]
chk('validated_qid_equals_paid_qid_hypothetical', r[1].get('quote_id') == 'q-1' and len(b['pays']) == 1 and b['pays'][0]['to'] == GOOD_TO, {'results': r, 'pays': b['pays']})
chk('one_quote_post_only', sum(1 for c in b['market_calls'] if c['url'].endswith('/api/supply')) == 1, b['market_calls'])
chk('replay_no_double_payment', len(b['pays']) == 1 and r[2].get('reason') == 'existing_intent_unknown', r[2])
chk('confirm_uses_official_endpoint', any(c['url'].endswith('/api/supply') and (c['json'] or {}).get('tx_hash') for c in b['market_calls']), [c['url'] for c in b['market_calls']])
c = V['forged_capture_attacker_payee_typo_proofs']; chk('forged_capture_rejected_before_pay', not c['pays'], {'results': c['results'], 'pays': c['pays']})
d = V['unknown_ledger_and_stock_held']; chk('unknown_ledger_or_stock_held_rejected_before_pay', not d['pays'], {'results': d['results'], 'pays': d['pays']})
e = V['wei_total_mismatch']; chk('wei_equals_total_times_credit_wei', not e['pays'], {'results': e['results'], 'pays': e['pays']})
n = V['pre_network_negatives_valid_capture']
chk('pre_network_negatives', not n['pays'] and not n['market_calls'] and all(x.get('status') == 'blocked' for x in n['results']), dict(zip(NEG, [x.get('reason') for x in n['results']])))
for k in [k for k in V if k.startswith('neg_capture_')]:
    chk(k, not V[k]['pays'] and not V[k]['market_calls'], [x.get('reason') for x in V[k]['results'] or []])
chk('test_py_nonvacuous', False, 'test.py는 kit.testing에서 run이 무조건 blocked를 반환하는 것만 확인(계약 미검증)')
out['properties'] = P; out['passed'] = sum(v['pass'] for v in P.values()); out['failed'] = sorted(k for k, v in P.items() if not v['pass'])
out['driver_exits'] = {k: v['exit'] for k, v in V.items()}
(T / 'SEMANTIC_TEST_RESULTS.json').write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
print(json.dumps({'passed': out['passed'], 'failed': out['failed'], 'driver_exits': out['driver_exits']}, ensure_ascii=False))
sys.exit(1 if out['failed'] or any(out['driver_exits'].values()) else 0)
