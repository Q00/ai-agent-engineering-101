"""Read-only production inspection + isolated reproductions. No live wallet/network/market calls."""
from pathlib import Path
from types import SimpleNamespace
import ast, copy, hashlib, json, os, tempfile, time

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
FAILED = ROOT / 'evaluation/sales-readiness/existing-offer-20261125T094841/failed-source'
KIT = ROOT.parents[2] / 'scripts/round4/agent_kit.py'
reports = {}
source_hashes = {}

def load(path):
    raw = path.read_bytes()
    source_hashes[str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)] = hashlib.sha256(raw).hexdigest()
    ns = {'__file__': str(path), '__name__': 'isolated_diagnostic'}
    exec(compile(raw.decode('utf-8-sig'), str(path), 'exec'), ns)
    return ns

class Response:
    status_code = 200
    def __init__(self, value): self.value = value
    def json(self): return copy.deepcopy(self.value)

kit = SimpleNamespace(testing=False, name='kimchyoungman', shop_url='https://fixture.invalid',
                      market='https://fixture.invalid', token=lambda role: 'FIXTURE-NOT-A-TOKEN')
unit = {'unit':'u-668328692249', 'sku':'G0026722f', 'grade':'A', 'cost':3190,
        'name':'FIXTURE-PRODUCT', 'expires_at':None,
        'cert':{'cert':{'unit':'u-668328692249','sku':'G0026722f','shop':'kimchyoungman'},'sig':'FIXTURE'}}
original_files = [ROOT/'checkout_state_v3.json', ROOT/'adoption_claim.json', ROOT/'.kit/gas_budget_guard.sqlite3', ROOT/'card.json']
def snapshot():
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None for p in original_files}
before = snapshot()
old_cwd = Path.cwd()
with tempfile.TemporaryDirectory(prefix='isolated-', dir=OUT) as work:
    os.chdir(work)
    try:
        ns = load(FAILED/'shop_checkout_status/logic.py')
        rec = {'sku':unit['sku'], 'unit':unit['unit'], 'state':'SIGNED', 'jwt':'FIXTURE.NO.REAL-SIGNATURE', 'payload':{}}
        state = json.dumps({'schema':'checkout-state-v3','reservations':{'q4':rec}}).encode()
        Path('checkout_state_v3.json').write_bytes(state)
        ns['SH'] = hashlib.sha256(state).hexdigest()
        ns['JH'] = hashlib.sha256(rec['jwt'].encode()).hexdigest()
        rows = {}
        for mode in ('actual_units_schema', 'items_only_wrong_root', 'items_plus_invented_price'):
            inv = {'units':[copy.deepcopy(unit)]}
            if mode != 'actual_units_schema': inv = {'items':[copy.deepcopy(unit)]}
            if mode == 'items_plus_invented_price': inv['items'][0]['price'] = 4500
            def get(url, **kwargs):
                if url.endswith('/api/inventory'): return Response(inv)
                if url.endswith('/api/chain'): return Response({'credit_wei':10**15})
                if url.endswith('/api/shops'): return Response({'shops':[{'url':kit.shop_url}]})
                raise AssertionError('unknown fixture route: '+url)
            ns['httpx'] = SimpleNamespace(get=get)
            try:
                ns['valid'](kit, rec)
                rows[mode] = 'accepted'
            except Exception as exc:
                rows[mode] = str(exc)
        assert rows == {'actual_units_schema':'inventory_terms', 'items_only_wrong_root':'inventory_terms', 'items_plus_invented_price':'accepted'}, rows
        reports['historical_v16_schema_mismatch'] = rows

        ns = load(FAILED/'publish_shop_card/logic.py')
        advertised = dict(unit, list_price=4500)
        def get(url, **kwargs):
            if url.endswith('/api/inventory'): return Response({'units':[advertised]})
            if url.endswith('/api/chain'): return Response({'credit_wei':10**15})
            raise AssertionError('unknown fixture route')
        ns['httpx'] = SimpleNamespace(get=get)
        Path('adoption_claim.json').write_text('{corrupt', encoding='utf-8')
        result = ns['run']({}, kit)
        assert result.get('products') == 1, result
        reports['historical_v7_publisher_ignores_corrupt_claim'] = {'result':result, 'claim_state':'corrupt', 'advertised':True}

        ns = load(ROOT/'tools/existing_offer_validate/logic.py')
        calls = []
        def denied_get(url, **kwargs):
            calls.append(url)
            raise AssertionError('fixture_blocked_route:'+url)
        ns['httpx'] = SimpleNamespace(get=denied_get)
        testns = load(ROOT/'tools/existing_offer_validate/test.py')
        testkit = SimpleNamespace(**dict(vars(kit), testing=True))
        testns['test'](ns['run'], testkit)
        result = ns['run']({}, testkit)
        assert result.get('verified') is False and calls and calls[0].endswith('/api/shops/kimchyoungman/offer')
        reports['active_validator_false_positive_test'] = {'selftest_passed':True,'actual_result':result,'routes_attempted':calls,'crypto_verification_implemented':False}

        ns = load(ROOT/'tools/shop_checkout_status/logic.py')
        result = ns['run']({'text':'G0026722f 구매합니다','data':{'sku':'G0026722f'},'task_id':'FIXTURE-DIAGNOSTIC'}, kit)
        assert result.get('reason') == 'offer_gateway_verification_failed', result
        reports['active_v17_is_deliberately_disabled'] = result
    finally:
        os.chdir(old_cwd)

# Execute the actual Signer.do function with entirely fake objects, no Signer init,
# wallet keys, server, network or genuine cryptographic signature.
raw = KIT.read_bytes()
source_hashes[str(KIT)] = hashlib.sha256(raw).hexdigest()
tree = ast.parse(raw.decode('utf-8-sig'))
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Signer')
method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'do')
seen = []
def fake_jwt_sign(key, payload):
    seen.append({'key_is_fixture': key == 'FIXTURE-NOT-A-KEY', 'payload':payload})
    return 'FIXTURE-NOT-A-REAL-JWT'
g = {'time':time, 'mk':SimpleNamespace(jwt_sign=fake_jwt_sign), 'maroo':SimpleNamespace(CREDIT_WEI=10**15)}
exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])), str(KIT), 'exec'), g)
fake = SimpleNamespace(caps={'fixture-cap':{'ops':{'sign_jwt','pay'},'roles':{'shop'},'until':time.time()+60,'pay_limit':20000,'sent':[]}},keys={'shop':'FIXTURE-NOT-A-KEY'})
signed = g['do'](fake, {'cap':'fixture-cap','op':'sign_jwt','role':'shop','testing':True,'payload':{'test':'ONLY-FIXTURE'}})
payment = g['do'](fake, {'cap':'fixture-cap','op':'pay','role':'shop','testing':True,'to':'FIXTURE','wei':1,'data':''})
assert signed == 'FIXTURE-NOT-A-REAL-JWT' and len(seen) == 1 and payment == '0x'+'0'*64
reports['official_testing_boundary'] = {'testing_true_reaches_jwt_signer':True,'testing_true_pay_mocked':True,'real_key_or_signature_used':False,'network_used':False}
after = snapshot()
assert before == after, 'Production state changed during diagnosis'
report = {'diagnostic_only':True,'fixture_only':True,'production_changed_by_this_script':False,'production_file_hashes_before':before,'production_file_hashes_after':after,'source_sha256':source_hashes,'findings':reports,'all_reproductions_confirmed':True}
(OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2), encoding='utf-8')
print(json.dumps(report,ensure_ascii=True,indent=2))
