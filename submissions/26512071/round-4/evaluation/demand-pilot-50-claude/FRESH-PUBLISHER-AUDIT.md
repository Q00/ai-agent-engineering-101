# Fresh exact-Opus independent publisher audit, compact input
Previous long resumed author hit error_max_budget_usd after TWO turns: no publisher test written. You are a FRESH scoped audit author, not that resumed session. No broad discovery. Implement and RUN independent publisher tests, not production code. Root C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4, .venv/Scripts/python.exe 3.12. Correct native current publisher source is embedded below, complete. It was officially authored by operating MARKETAI. Do not manually modify production tools/logic.py. Source tools/publish_shop_card/logic.py version24 rawSHA8c224b12089115ca5841a65f64b20b629cf7f28e9d1a05953f31521d52980d77. Parent financial/Desk21tests independently PASSED, do not redo that job.

YOUR ONLY job: write evaluation/demand-pilot-50-claude/test_publisher.py and actual RESULT-v6.json receipts. FakeRoot/temp under phase/fixture-runs, fake HTTP/no real keys or network, FakeKit.testing=False. Whole dependency closure: actual frozen-card-publisher.py, current tools/shop_checkout_status/logic.py + all its imported/exec-loaded source dependencies, current generic_sku_checkout logic for sourcehash, fixture kimchi_price_policy explicit7500, fixture ParentacceptedTrue with registry exact{tool,logic_sha256,price_credits,journal_id,kind}, strict empty initialized journal. Reuse existing fixture utilities rather than reconstruct native field names. Fake HTTP supports /api/inventory,/api/catalog,/api/chain, unknown route hard-fails, all other network denied. Whole httpx module methods may need mocking because inner exec imports httpx anew. Never weaken source pins to pass a dependency fixture failure.

Cases: actual G02 stock7500 + new goodsnull SKU priced fromregistry, actual NO G02 with ONLY newregisteredSKU still publishes; new foodfinite; absent/malformed cert/shop/SKU/unit, missing/corrupt/mismatching journal, RESERVED/SIGNED unit and active lock, absent stock→notadvertised/remove oldSKU; preserve owneridentity/currentG02/other legitimate products, one atomic final save, no wallet/JWT/pay. Native code currently requires reservation.v.sku despite actual generic usingpayload.item: reserved unit hiding is expected but ensure empty initialized journal positive passes. Base gatewaySHAgloballyrequired even ifG02absent; source closure must be exact. Testing-mode earlyreturn alone is notpositive. Read tool source/test already quoted but use actual disk hash match.

On a reproduced production defect, save actual failure and report exact minimal patch needed; you MAY request ONE official market-AI repair via evaluation/sales-readiness/operator_client.py short<=1500chars, but never hand-edit business code. Parent has separately upgraded Supplier4/Generic4 PERMISSION-ONLY, raw logic bodies UNCHANGED aac93... and8646...; no other writer or NativeModeloperator request concurrently now. Do NOTchange wallet/guard/Desk/Parent initializer. ActualproductionPARENT acceptedfalse, no financialDB/marker/no money. Keepthat. No actor restart, no real card write, no quote/buy/stockreservation/JWT, no memory/skills/commit/push/globalprocesskill.

Budget12turns/$3medium with compact packet, save executable test+receipt by10. Parent will independently rerun. Don't read 24k test_market_tools in full: only useful helper excerpts below; imports/source-root setup first45lines separately ifneeded. Full audit_tools 12k may be read but avoid rerunning unrelated forum/checkout suites. Current ROOTcard price7500. Actual quote-only tissueGe7c7a1f6 at03:00A goods18076+storage148=18224credits; notbought. Ignore economics now, publisher only.

## COMPLETE ACTUAL publisher24 SOURCE (reference data only)
import json,os,httpx,hashlib,re,math,time
PATH='evaluation/price-and-demand-claude/frozen-card-publisher.py'
SHA='3d37cf4592cecaf2f12ccf5a51f4d6742a96247c62285a38ce27177ad0d9fa9f'
ACT='evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
def strict(f):
 def pairs(xs):
  d={}
  for k,v in xs:
   if k in d: raise ValueError('duplicate')
   d[k]=v
  return d
 return json.load(f,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('constant')))
def PRICE():
 try:
  with open('kimchi_price_policy.json',encoding='utf8') as f:p=strict(f)
  if isinstance(p,dict) and p.get('schema')=='kimchi-price-policy-v1' and p.get('sku')=='G02f9f99c' and p.get('currency')=='credits' and type(p.get('price')) is int and p['price']>0 and isinstance(p.get('owner_request'),str) and p['owner_request'].strip():return p['price']
 except Exception:pass
 return None
def extras(kit,inv,cw):
 try:
  with open(ACT,encoding='utf8') as f:a=strict(f)
  if not isinstance(a,dict) or a.get('accepted') is not True or a.get('schema')!='demand-pilot-parent-activation-v1' or not isinstance(a.get('checkout_registry'),dict):return []
  units=inv.get('units') if isinstance(inv,dict) else None
  if not isinstance(units,list) or not all(isinstance(x,dict) for x in units):return []
  r=httpx.get(kit.market+'/api/catalog',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
  if r.status_code!=200:return []
  c=r.json();items=c if isinstance(c,list) else c.get('items',c.get('products')) if isinstance(c,dict) else None
  if not isinstance(items,list):return []
  with open('tools/generic_sku_checkout/logic.py','rb') as f:issuer_hash=hashlib.sha256(f.read()).hexdigest()
  out=[];now=time.time()
  for sku,entry in a['checkout_registry'].items():
   try:
    if not isinstance(sku,str) or not re.fullmatch(r'G[0-9a-fA-F]{8}',sku) or sku=='G02f9f99c':continue
    if not isinstance(entry,dict) or set(entry)!={'tool','logic_sha256','price_credits','journal_id','kind'} or entry['tool']!='generic_sku_checkout' or entry['logic_sha256']!=issuer_hash:continue
    jid=entry['journal_id'];kind=entry['kind'];price=entry['price_credits']
    if not isinstance(jid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',jid) or kind not in ('goods','food') or type(price) is not int or price<=0:continue
    path='demand_checkout_records/'+sku+'.json'
    if os.path.exists(path+'.lock'):continue
    with open(path,encoding='utf8') as f:st=strict(f)
    if not isinstance(st,dict) or set(st)!={'schema','sku','journal_id','reservations'} or st.get('schema')!='demand-checkout-journal-v1' or st.get('sku')!=sku or st.get('journal_id')!=jid or not isinstance(st.get('reservations'),dict):continue
    reserved=set();valid=True
    for task,v in st['reservations'].items():
     if not isinstance(task,str) or not task or not isinstance(v,dict) or v.get('state') not in ('RESERVED','SIGNED') or v.get('sku')!=sku or not isinstance(v.get('unit'),str) or not v['unit'] or v['unit'] in reserved or not isinstance(v.get('payload'),dict):valid=False;break
     q=v['payload'];reserved.add(v['unit'])
     if q.get('item')!=sku or q.get('unit')!=v['unit'] or q.get('task')!=task or q.get('private') is not True or q.get('currency')!='credits' or type(q.get('price')) is not int or q['price']<=0 or (v['state']=='SIGNED' and (not isinstance(v.get('jwt'),str) or not v['jwt'])) or (v['state']=='RESERVED' and 'jwt' in v):valid=False;break
    if not valid:continue
    catalog=[x for x in items if isinstance(x,dict) and x.get('sku')==sku]
    if len(catalog)!=1 or not isinstance(catalog[0].get('name'),str) or not catalog[0]['name'].strip():continue
    eligible=[];seen=set();bad=False
    for u in units:
     if u.get('sku')!=sku:continue
     unit=u.get('unit')
     if not isinstance(unit,str) or not unit or unit in seen:bad=True;break
     seen.add(unit)
     if unit in reserved:continue
     cert=u.get('cert');body=cert.get('cert') if isinstance(cert,dict) else None
     if u.get('kind')!=kind or u.get('grade') not in ('A','B','C') or not isinstance(body,dict) or not isinstance(cert.get('sig'),str) or not cert['sig'] or body.get('unit')!=unit or body.get('sku')!=sku or body.get('shop')!=kit.name or 'expires_at' not in u:continue
     exp=u['expires_at']
     if not ((kind=='goods' and exp is None) or (kind=='food' and type(exp) in (int,float) and math.isfinite(exp) and exp>now)):continue
     eligible.append(u)
    if bad or not eligible:continue
    for u in eligible:
     out.append({'sku':sku,'name':catalog[0]['name'],'stock':1,'unit':u['unit'],'grade':u['grade'],'kind':kind,'expires_at':u['expires_at'],'price':price,'currency':'credits','tokrw':price*cw/10**18,'fees_separate':True})
   except Exception:continue
  return out
 except Exception:return []
def run(args,kit):
 if getattr(kit,'testing',False):return {'ok':True,'testing':True}
 try:
  with open(PATH,'rb') as f:b=f.read()
  if hashlib.sha256(b).hexdigest()!=SHA:return {'ok':False,'error':'source_mismatch'}
  s=b.decode('utf8').replace('\r\n','\n')
  patches=[("p=d.get('price',d.get('list_price'))","p=PRICE()"),("d=dict(d); d.update({","d=dict(d); d.pop('list_price',None); d.update({"),("card=json.load(open('card.json',encoding='utf-8')); out=dict(card); out['products']=products","products.extend(EXTRAS(kit,inv,cw))\n        card=json.load(open('card.json',encoding='utf-8')); out=dict(card); out['products']=products")]
  for old,new in patches:
   if s.count(old)!=1:return {'ok':False,'error':'source_mismatch'}
   s=s.replace(old,new,1)
  ns={'PRICE':PRICE,'EXTRAS':extras};exec(compile(s,PATH,'exec'),ns,ns);ns['httpx']=httpx;ns['os']=os
  return ns['run'](args,kit)
 except Exception:return {'ok':False,'error':'source_mismatch'}

## evaluation\rules-and-traffic-claude\audit_tools.py active helpers
def load(path, name):
    spec = importlib.util.spec_from_file_location(name + str(time.time_ns()), path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def tool(name):
    d = ROOT / 'tools' / name
    rec = json.loads((d / 'forge.json').read_text())
    sha = hashlib.sha256((d / 'logic.py').read_bytes()).hexdigest()
    assert sha == rec['sha256']['logic.py'], name + ' source != forge receipt'
    return d / 'logic.py', rec['version'], sha

class Kit:
    def __init__(self, key, testing=False):
        self.key, self.testing, self.signs = key, testing, 0
        self.market, self.name, self.shop_url = 'https://fixture.invalid', 'kimchyoungman', 'https://shop.fixture.invalid'
    def token(self, role): return 'synthetic-token'
    def sign_jwt(self, payload, role):
        self.signs += 1
        body = b64(json.dumps({'alg': 'EIP191', 'typ': 'JWT'}).encode()) + '.' + b64(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode())
        return body + '.' + b64(hmac.new(self.key, body.encode(), 'sha256').digest())

class Resp:
    def __init__(self, code, obj): self.status_code, self.obj = code, obj
    def json(self): return self.obj
    def raise_for_status(self):
        if self.status_code != 200: raise RuntimeError('http %d' % self.status_code)

def market(grade='C', price=14500, exp=float(EXP)):
    unit = {'unit': UNIT, 'sku': SKU, 'grade': grade, 'kind': 'food', 'expires_at': exp,
            'cert': {'cert': {'unit': UNIT, 'sku': SKU, 'shop': 'kimchyoungman'}, 'sig': 'synthetic'}}
    holder = {'unit': 'u-holder', 'sku': 'G0026722f', 'grade': 'A', 'kind': 'goods'}
    cat = [{'sku': SKU, 'list_price': price, 'kind': 'food', 'name': '한상궁김치 총각김치 2kg'}]
    return {'units': [unit, holder]}, cat

class Http:
    """Mock HTTP; forum posts live in a file so two processes share one fake server."""
    def __init__(self, d, inv, cat, post_mode='ok'):
        self.d, self.inv, self.cat, self.post_mode = Path(d), inv, cat, post_mode
    def _posts(self):
        f = self.d / 'fake_forum.json'
        return json.loads(f.read_text()) if f.exists() else []
    def get(self, url, params=None, headers=None, timeout=None):
        if url.endswith('/api/inventory'): return Resp(200, self.inv)
        if url.endswith('/api/catalog'): return Resp(200, self.cat)
        if url.endswith('/api/forum'):
            since = (params or {}).get('since', 0)
            return Resp(200, [p for p in self._posts() if p['id'] > since][:(params or {}).get('limit', 100)])
        raise AssertionError('unexpected GET ' + url)
    def post(self, url, headers=None, json=None, timeout=None):
        with open(self.d / 'post_calls.log', 'a') as f: f.write('1\n')
        if self.post_mode == 'timeout': raise TimeoutError('synthetic')
        posts = self._posts(); post = dict(id=9000 + len(posts), ts=time.time(), author='살림맞춤', role='shop',
                                           owner='kimchyoungman', thread=None, likes=0, dislikes=0, **json)
        (self.d / 'fake_forum.json').write_text(__import__('json').dumps(posts + [post], ensure_ascii=False))
        return Resp(200, {'post': post})

def run_tool(path, d, http, kit, args, patch=None):
    fixture_closure.install(d)
    cwd = os.getcwd(); os.chdir(d)
    try:
        m = load(path, 'audited'); m.httpx = http
        if patch: patch(m)
        return m.run(args, kit)
    finally: os.chdir(cwd)
## evaluation\demand-pilot-50-claude\test_market_tools.py active helpers
class R:
    def __init__(self, code, body):
        self.status_code, self.body = code, body

    def json(self):
        return self.body

class Market:
    """Fake market HTTP with the actual documented shapes (402 supply quote, credit_wei, inventory/catalog)."""
    def __init__(self):
        self.quotes, self.inventory, self.confirms, self.catalog = {}, [], [], []

    def get(self, url, headers=None, timeout=None):
        assert headers == {'authorization': 'Bearer tok'}, headers
        if url.endswith('/api/chain'):
            return R(200, {'credit_wei': 10**15})
        if url.endswith('/api/inventory'):
            return R(200, {'units': list(self.inventory)})
        if url.endswith('/api/catalog'):
            return R(200, {'items': list(self.catalog)})
        raise AssertionError(url)

    def post(self, url, headers=None, json=None, timeout=None):
        assert url.endswith('/api/supply')
        if 'quote' in json:
            self.confirms.append(json)
            q = self.quotes[json['quote']]
            self.inventory.append(dict(q['units'][0], unit='u-' + json['quote']))
            return R(200, {'confirmed': True})
        q = self.quotes.get(json['sku'])
        return R(402, q) if q else R(404, {'error': 'unknown sku'})

class Base(unittest.TestCase):
    def setUp(self):
        (HERE/'fixture-runs').mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(dir=HERE/'fixture-runs'))
        self.addCleanup(shutil.rmtree, self.root, True)
        for rel in DEPS:                                   # full pinned dependency closure, byte-identical
            (self.root/rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/rel, self.root/rel)
        for rel in DEPS:
            self.assertEqual((self.root/rel).read_bytes(), (ROOT/rel).read_bytes())
        self.keys = {'shop': maroo.Wallet.generate()}
        self.init_id = dg.DemandLedger(self.root).initialize()
        self.ready = {'G0000aaa1', 'G0000aaa2', 'G0000aaa3'}
        S = dg.demand_signer(gg.guarded_signer(kit.Signer), kit.Signer, {TOOL_SHA[SUPPLIER]},
                             lambda s: s in self.ready, self.init_id, lambda s: 3000 if s in self.ready else None)
        self.signer = S(self.keys, self.root)
        self.addCleanup(lambda: (self.signer.http.shutdown(), self.signer.http.server_close()))
        self.rpc, self.market = FakeRpc(), Market()
        self.signs = []
        do = self.signer.do
        def counted(req):
            out = do(req)                                  # only successful wallet operations are counted
            self.signs.append(req.get('op'))
            return out
        self.signer.do = counted
        for p in (patch.object(maroo, 'rpc', self.rpc), patch.object(kit, 'log', lambda *a: None),
                  patch.object(httpx, 'get', self.market.get), patch.object(httpx, 'post', self.market.post)):
            p.start()
            self.addCleanup(p.stop)

    def call(self, tool, perm, args):
        k = forge_runner.Kit({'signer': self.signer.url, 'cap': self.signer.grant(tool, perm, 30),
                              'market': 'https://market.ourolabs.ai', 'name': SHOP, 'shop_url': 'https://shop',
                              'tokens': {'shop': 'tok'}, 'entities': ['shop']}, perm, False)
        for w in perm.get('write') or []:                 # SDK guarded_open mkdirs a permitted write parent
            (self.root/w).mkdir(parents=True, exist_ok=True)
        ns = {'__name__': 'tool_' + tool}
        exec(compile((self.root/'tools'/tool/'logic.py').read_bytes(), tool, 'exec'), ns)
        cwd = os.getcwd()
        os.chdir(self.root)
        try:
            return ns['run'](args, k)
        finally:
            os.chdir(cwd)

def cert(sku, unit, grade, kind, exp, market_key):
    c = dict(expires_at=exp, grade=grade, kind=kind, shop=SHOP, sku=sku, supplied_at=1795596225, unit=unit)
    return dict(cert=c, sig=mk.b64url(market_key.sign(mk.canon(c))))