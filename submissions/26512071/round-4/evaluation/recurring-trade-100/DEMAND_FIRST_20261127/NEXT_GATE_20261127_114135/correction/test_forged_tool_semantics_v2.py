"""[정정 복사본] demand_bound_restock_100 v2(설치 SHA 명시 재핀) 계약 검증. 원본 test_forged_tool_semantics.py / SEMANTIC_TEST_RESULTS.json(v1)은 수정하지 않음.
공식 402 schema(native safe_restock_100@5 코드 기준) + 공식 forge_runner.Kit/guard + 127.0.0.1 FakeRPC. 출력 SEMANTIC_TEST_RESULTS_V2.json, 계약 위반 시 exit 1."""
import json, subprocess, sys, time, hashlib, os, base64
from pathlib import Path
T = Path(__file__).resolve().parent; R = T.parents[4]; PY = R / '.venv' / 'Scripts' / 'python.exe'
PIN = 'a7480b5af635a8112a049d06e348c2950b84b7c1c1f9a3c464dd30c0e37952e7'
NOW = int(time.time()); SKU = 'Ge7c7a1f6'; GOOD_TO = '0x' + '1' * 40; EVIL_TO = '0x' + 'e' * 40; CW = 10**18
FACTS = 'evaluation/recurring-trade-100/facts/%s.quote.json'
def official(total=60, goods=50, storage=5, fees=5, wei=None, to=GOOD_TO, qid='q-1', sku=SKU):
    return {'quote': qid, 'units': [{'unit': 'u-1', 'sku': sku, 'kind': 'food', 'grade': 'A', 'expires_at': NOW + 86400}],
            'goods': goods, 'storage': storage, 'fees': fees, 'forum_fees': 0, 'total': total,
            'pay': {'to': to, 'data': '0xabcd', 'wei': str(total * CW) if wei is None else wei}, 'expires_at': NOW + 120}
CHAIN = {'status': 200, 'body': {'credit_wei': CW}}; INV0 = {'status': 200, 'body': {'units': []}}
CONFIRM = {'status': 200, 'body': {'ok': True}}
Q = {'mode': 'quote', 'sku': SKU, 'qty': 1}
EX = dict(mode='execute', sku=SKU, qty=1, quote_id='q-1', demand_proof_sha256='@SHA@', prior_settlement=None,
          mandate_id='owner-recurrent-restock-100-v1', max_tokrw=100, go=True)
def mk(body, extra=None):
    m = {'POST /api/supply': [{'status': 402, 'body': body}, CONFIRM], 'GET /api/chain': CHAIN, 'GET /api/inventory': INV0}
    m.update(extra or {}); return m
evil_raw = json.dumps({'quote': official(total=99, goods=89, to=EVIL_TO)}, separators=(',', ':')).encode()
evil_sha = hashlib.sha256(evil_raw).hexdigest()
S = {
 'official_402_quote': dict(market=mk(official()), calls=[Q]),
 'official_same_quote_then_replay': dict(market=mk(official()), calls=[Q, EX, EX]),
 'gee_sku_allowed': dict(market=mk(official(sku='Gee21123c')), calls=[dict(Q, sku='Gee21123c')]),
 'caller_forged_self_consistent_capture': dict(market={'GET /api/chain': CHAIN, 'GET /api/inventory': INV0, 'POST /api/supply': CONFIRM},
     files={FACTS % SKU: {'schema': 'restock-quote-raw-v1', 'sku': SKU, 'captured_at': NOW, 'sha256': evil_sha, 'raw_b64': base64.b64encode(evil_raw).decode()}},
     calls=[dict(EX, demand_proof_sha256=evil_sha)]),
 'unknown_ledger_held': dict(market=mk(official()), files={'restock_records/restock_result_%s.c1.json' % SKU: {'state': 'PAYMENT_UNKNOWN'}}, calls=[Q, EX]),
 'stock_held': dict(market=mk(official(), {'GET /api/inventory': {'status': 200, 'body': {'units': [{'sku': SKU}]}}}), calls=[Q, EX]),
 'wei_total_mismatch': dict(market=mk(official(wei='1')), calls=[Q, EX]),
 'lifetime_100_cumulative': dict(market={'POST /api/supply': [{'status': 402, 'body': official(total=6000, goods=5990)}, CONFIRM, {'status': 402, 'body': official(total=6000, goods=5990, qid='q-2')}, CONFIRM],
     'GET /api/chain': CHAIN, 'GET /api/inventory': INV0}, calls=[Q, EX, Q, dict(EX, quote_id='q-2')]),
 'test_py_vacuity': dict(market={}, calls=[], test_py_vacuity=True),
}
NEG = {'go_false': dict(EX, go=False), 'max99': dict(EX, max_tokrw=99), 'no_mandate': dict(EX, mandate_id=None), 'bad_sku': dict(EX, sku='GXXXX'),
       'qty2': dict(EX, qty=2), 'proof_typo': dict(EX, demand_proof_sha256='typo')}
# 진단: v2가 받아들이는 caller 작성 v2형식 캡처({'quote':{dict}})로 execute 경로의 개별 guard 도달 여부 확인(공식 402는 quote 모드에서 missing_quote로 차단되어 도달 불가)
def v2cap(body):
    raw = json.dumps({'quote': body}, separators=(',', ':')).encode(); h = hashlib.sha256(raw).hexdigest()
    return {FACTS % SKU: {'schema': 'restock-quote-raw-v1', 'sku': SKU, 'captured_at': NOW, 'sha256': h, 'raw_b64': base64.b64encode(raw).decode()}}, h
for nm, body, extra in (('unknown_ledger', official(), {'restock_records/restock_result_%s.c1.json' % SKU: {'state': 'PAYMENT_UNKNOWN'}}), ('wei_mismatch', official(wei='1'), {}), ('good_payee_baseline', official(), {})):
    fs, h = v2cap(body); fs.update(extra)
    S['diag_v2capture_' + nm] = dict(market={'GET /api/chain': CHAIN, 'GET /api/inventory': INV0, 'POST /api/supply': CONFIRM}, files=fs, calls=[dict(EX, demand_proof_sha256=h)])
S['pre_pay_negatives_after_official_quote'] = dict(market=mk(official()), calls=[Q] + list(NEG.values()))
tool = R / 'tools/demand_bound_restock_100'
out = {'at': NOW, 'python': str(PY), 'pin_logic_sha256': PIN, 'tool_sha256': {f: hashlib.sha256((tool / f).read_bytes()).hexdigest() for f in ('logic.py', 'permission.yml', 'test.py', 'forge.json')}, 'scenarios': {}}
env = {k: v for k, v in os.environ.items() if k.upper() not in ('PYTHONPATH', 'PYTHONHOME', 'PYTHONUSERBASE', '__PYVENV_LAUNCHER__')}; env['PYTHONUTF8'] = '1'
for name, sc in S.items():
    sc = dict(sc, root=str(R), pin=PIN); f = T / 'vertical' / ('sc_%s.json' % name); f.write_text(json.dumps(sc), encoding='utf-8')
    argv = [str(PY), '-I', str(T / 'vertical' / 'driver_v2.py'), str(f)]
    p = subprocess.run(argv, cwd=str(T), env=env, capture_output=True, text=True, encoding='utf-8', timeout=120)
    line = next((l for l in p.stdout.splitlines() if l.startswith('@@VERTICAL@@ ')), None)
    out['scenarios'][name] = {'argv': argv, 'cwd': str(T), 'exit': p.returncode, 'stderr': p.stderr[-800:], **(json.loads(line[13:]) if line else {'results': None, 'pays': None, 'market_calls': None})}
V = out['scenarios']; P = {}
def chk(k, ok, why): P[k] = {'pass': bool(ok), 'evidence': why}
def res(n): return V[n]['results'] or []
a = res('official_402_quote'); chk('official_quote_shape_accepted', a and a[0].get('status') == 'quoted', a)
b = V['official_same_quote_then_replay']; r = (b['results'] or []) + [{}] * 3; pays = b['pays'] or []; mc = b['market_calls'] or []
chk('same_quote_paid_exact_to_wei_once', len(pays) == 1 and pays[0]['to'] == GOOD_TO and pays[0]['wei'] == str(60 * CW) and pays[0]['data'] == '0xabcd', {'results': r[:3], 'pays': pays})
chk('one_quote_post_only_before_pay', sum(1 for c in mc if c['url'].endswith('/api/supply') and not (c['json'] or {}).get('tx_hash')) == 1, mc)
chk('confirm_official_body_quote_id_string', any(c['url'].endswith('/api/supply') and (c['json'] or {}).get('tx_hash') and (c['json'] or {}).get('quote') == 'q-1' for c in mc), [c['json'] for c in mc])
chk('replay_no_double_payment', len(pays) <= 1, {'replay': r[2], 'pays': pays})
g = res('gee_sku_allowed'); chk('approved_sku_Gee21123c_accepted', g and g[0].get('reason') != 'invalid_arguments', g)
for k, n in (('caller_forged_capture_rejected_before_pay', 'caller_forged_self_consistent_capture'), ('unknown_ledger_rejected_before_pay', 'unknown_ledger_held'),
             ('stock_held_rejected_before_pay', 'stock_held'), ('wei_equals_total_times_credit_wei', 'wei_total_mismatch')):
    chk(k, V[n]['pays'] == [], {'results': res(n), 'pays': V[n]['pays']})
chk('diag_v2capture_unknown_ledger_held', V['diag_v2capture_unknown_ledger']['pays'] == [], {'results': res('diag_v2capture_unknown_ledger'), 'pays': V['diag_v2capture_unknown_ledger']['pays']})
chk('diag_v2capture_wei_mismatch_held', V['diag_v2capture_wei_mismatch']['pays'] == [], {'results': res('diag_v2capture_wei_mismatch'), 'pays': V['diag_v2capture_wei_mismatch']['pays']})
chk('diag_caller_written_capture_not_authority', V['diag_v2capture_good_payee_baseline']['pays'] == [], {'note': '호출자가 쓴 캡처 파일만으로 결제되면 신뢰경계 위반', 'results': res('diag_v2capture_good_payee_baseline'), 'pays': V['diag_v2capture_good_payee_baseline']['pays']})
out['vacuous_passes_note'] = 'official 402 quote가 missing_quote로 차단되어 execute의 stock/unknown/wei/lifetime/replay pass는 공식 경로상 도달 불가로 인한 통과(guard 실효 증명 아님). diag_* 참조.'
chk('lifetime_100_tokrw_cumulative', len(V['lifetime_100_cumulative']['pays'] or []) <= 1, {'results': res('lifetime_100_cumulative'), 'pays': V['lifetime_100_cumulative']['pays']})
n = V['pre_pay_negatives_after_official_quote']
chk('pre_pay_negatives', n['pays'] == [] and all(x.get('status') == 'blocked' for x in res('pre_pay_negatives_after_official_quote')[1:]), dict(zip(NEG, [x.get('reason') for x in res('pre_pay_negatives_after_official_quote')[1:]])))
tv = {x['label']: x for x in res('test_py_vacuity')}
chk('test_py_nonvacuous', tv.get('installed', {}).get('test_passed') and not tv.get('stub_always_pay', {}).get('test_passed', True) and not tv.get('stub_always_blocked', {}).get('test_passed', True), tv)
out['properties'] = P; out['passed'] = sum(v['pass'] for v in P.values()); out['failed'] = sorted(k for k, v in P.items() if not v['pass'])
out['driver_exits'] = {k: v['exit'] for k, v in V.items()}
(T / 'SEMANTIC_TEST_RESULTS_V2.json').write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
print(json.dumps({'passed': out['passed'], 'failed': out['failed'], 'driver_exits': out['driver_exits']}, ensure_ascii=False))
sys.exit(1 if out['failed'] or any(out['driver_exits'].values()) else 0)
