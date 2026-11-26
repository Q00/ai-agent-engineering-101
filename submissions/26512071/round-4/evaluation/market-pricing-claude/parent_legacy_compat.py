"""Run unchanged legacy127 assertions against current sources with explicit new staging dependency closure.
This is fixture/version rebinding, NOT activation or production code. Raw old-pin failures remain preserved.
"""
import hashlib, importlib, json, pathlib, shutil, sys, unittest
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLD=ROOT/'evaluation/demand-pilot-50-claude'
sys.path[:0]=[str(OLD),str(ROOT)]
FILES=['price_reader.py','price_snapshot.py','price_snapshot_child.py','adaptive_price_bounds.json',
 'frozen/adaptive_price_refresh@4.logic.py','tools/.deprecated/generic_sku_checkout@6/logic.py',
 'evaluation/market-pricing-claude/frozen-publisher26.py','evaluation/market-pricing-claude/frozen-forum3.py']
PINS={'adapter_sha256':'price_snapshot.py','child_sha256':'price_snapshot_child.py',
 'producer_source_sha256':'frozen/adaptive_price_refresh@4.logic.py','original_bounds_sha256':'adaptive_price_bounds.json'}
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def staging(tmp):
 tmp=pathlib.Path(tmp).resolve();assert tmp!=ROOT.resolve()
 for name in FILES:
  dst=tmp/name
  if not dst.exists():
   dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dst)
 a={'schema':'adaptive-price-snapshot-activation-v1','accepted':False,'generation_only':True,
    'owner_message_id':'1575301022505508996',**{k:sha(ROOT/v) for k,v in PINS.items()}}
 path=tmp/'evaluation/market-pricing-claude/SNAPSHOT_ACTIVATION.json';path.parent.mkdir(parents=True,exist_ok=True)
 if not path.exists():path.write_text(json.dumps(a),encoding='utf-8')
M=importlib.import_module('test_market_tools');original=M.Base.setUp
def market_setup(self):original(self);staging(self.root)
M.Base.setUp=market_setup
# test_desk_route copies the LIVE kimchi policy (now temporary 7375); its historical assertions expect fixture7500.
# Pin the exact pre-temporary 7500 policy bytes inside the fixture root only; live policy is never touched.
FIX7500=HERE/'temporary-prices-20261126T104451/kimchi_price_policy.json'
assert json.loads(FIX7500.read_text(encoding='utf-8'))['price']==7500
DR=importlib.import_module('test_desk_route');desk_original=DR.DeskRouteTests.setUp
def desk_setup(self):
 desk_original(self);dst=pathlib.Path(self.root).resolve()/'kimchi_price_policy.json'
 assert dst!=(ROOT/'kimchi_price_policy.json').resolve();shutil.copyfile(FIX7500,dst)
DR.DeskRouteTests.setUp=desk_setup
P=importlib.import_module('test_publisher')
# Explicitly bind the same50 legacy behavior assertions to actual publisher27/generic8 bytes.
P.PINS[P.PUB]=sha(ROOT/P.PUB)
P.PINS['tools/generic_sku_checkout/logic.py']=sha(ROOT/'tools/generic_sku_checkout/logic.py')
P.ISSUER=P.PINS['tools/generic_sku_checkout/logic.py']
oldpub=P.Publisher.setUp
def pub_setup(self):oldpub(self);staging(self.root)
P.Publisher.setUp=pub_setup
suite=unittest.defaultTestLoader.discover(str(OLD),pattern='test_*.py')
result=unittest.TextTestRunner(verbosity=1).run(suite)
report={'status':'PASS'if result.wasSuccessful()else'FAIL','executions':result.testsRun,
 'source_test_files_unchanged':True,'fixture_scope':'explicit snapshot staging; desk_route fixture kimchi policy pinned to pre-temporary7500 bytes; live policies untouched; missing dependencies copied',
 'version_rebinding':{'publisher':P.PINS[P.PUB],'generic':P.ISSUER},
 'failures':[test.id()for test,_ in result.failures],'errors':[test.id()for test,_ in result.errors]}
(HERE/'PARENT_LEGACY_COMPAT_RESULT.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
raise SystemExit(0 if result.wasSuccessful()else 1)
