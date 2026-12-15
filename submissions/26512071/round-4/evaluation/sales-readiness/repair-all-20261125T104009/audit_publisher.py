"""Publisher tests use real source/hash-gated gateway and isolated dependency fixtures."""
from pathlib import Path
import os,json,hashlib,tempfile,builtins,types
SELF=Path(__file__).resolve();ROOT=SELF.parents[3];OUT=SELF.parent
source=(ROOT/'tools/publish_shop_card/logic.py').read_bytes(); gateway=(ROOT/'tools/shop_checkout_status/logic.py').read_bytes()
ns={'__name__':'publisher_audit'};exec(compile(source,'actual_publisher','exec'),ns)
offer={'jwt':'fixture-only-never-deliver','payload':{'item':'G0026722f','unit':'u-668328692249','price':4500,'claim':'A','warranty_hours':0},'unit':{'sku':'G0026722f','unit':'u-668328692249','grade':'A','list_price':4500},'credit_wei':10**15}
def fixtureexec(code,g,l=None):
 builtins.exec(code,g,g if l is None else l)
 g['val']=lambda k:offer
 g['exec']=fixtureexec
ns['exec']=fixtureexec
fixture=Path(tempfile.mkdtemp(prefix='publisher-fixture-',dir=OUT));oldcwd=Path.cwd();os.chdir(fixture)
results={}
try:
 p=Path('tools/shop_checkout_status/logic.py');p.parent.mkdir(parents=True);p.write_bytes(gateway)
 rel=Path('tools/.deprecated/shop_checkout_status@22/logic.py');q=Path(rel);q.parent.mkdir(parents=True);q.write_bytes((ROOT/rel).read_bytes())
 original={'name':'fixture identity','skills':[{'id':'fixture'}],'description':'stale old promise','products':[{'old':True}]};Path('card.json').write_text(json.dumps(original))
 kit=types.SimpleNamespace(testing=False)
 r=ns['run']({},kit);card=json.loads(Path('card.json').read_text(encoding='utf-8'));assert r.get('ok') is True,r;assert len(card['products'])==1,card;assert card['name']==original['name'] and card['skills']==original['skills'];assert 'stale' not in card['description'];results['positive']=True
 for label,path in [('corrupt_claim','adoption_claim.json'),('unknown_lock','adoption_claim.lock')]:
  Path(path).write_text('{');r=ns['run']({},kit);card=json.loads(Path('card.json').read_text(encoding='utf-8'));assert card['products']==[],(label,card);assert '판매' in card['description'];Path(path).unlink();results[label+'_unavailable']=True
 old=Path('card.json').read_bytes();p.write_bytes(gateway+b'\n# fixture tamper\n');r=ns['run']({},kit);assert r.get('ok') is False,r;assert Path('card.json').read_bytes()==old;results['hash_mismatch_no_write']=True
 kit.testing=True;assert ns['run']({},kit).get('testing') is True;results['testing_no_io']=True
finally:os.chdir(oldcwd)
results['source_sha256']=hashlib.sha256(source).hexdigest();results['gateway_sha256']=hashlib.sha256(gateway).hexdigest();(OUT/'publisher-audit.json').write_text(json.dumps(results,indent=2));print(json.dumps(results,indent=2))
