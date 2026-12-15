"""Read-only post-activation public and local evidence checks."""
from pathlib import Path
import hashlib
import json
import urllib.request
import uuid
import psutil
import time
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
BASE = 'https://priced-expressed-glossary-starts.trycloudflare.com'
pre = json.loads((OUT/'pre.json').read_text())
gen = json.loads((OUT/'generation.json').read_text())
p = psutil.Process(gen['pid'])
assert abs(p.create_time()-gen['created']) < 0.001
assert set(c.pid for c in psutil.net_connections('tcp') if c.status=='LISTEN' and c.laddr.port in (18940,18840)) == {p.pid}
assert gen['toolbox_class'].endswith('TestIsolatedToolbox') and len(gen['test_denials']) == 4
assert all(hashlib.sha256((ROOT/s).read_bytes()).hexdigest()==h for s,h in gen['sha256'].items())
card = json.load(urllib.request.urlopen(BASE+'/.well-known/agent-card.json', timeout=30))
assert len(card['products']) == 1
url = card['supportedInterfaces'][0]['url']
answers = []
for text in ['무엇을 파나요?', 'G0026722f 가격만 문의합니다. 구매하지 않습니다']:
    body = {'jsonrpc':'2.0','id':uuid.uuid4().hex,'method':'SendMessage','params':{'message':{'messageId':uuid.uuid4().hex,'role':'ROLE_USER','parts':[{'text':text}]}}}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={'Content-Type':'application/json','A2A-Version':'1.0'})
    answer = json.load(urllib.request.urlopen(req,timeout=45))
    serialized = json.dumps(answer,ensure_ascii=False)
    assert 'checkout_jwt' not in serialized and 'eyJhbGci' not in serialized
    assert '4500' in serialized and 'G0026722f' in serialized and 'available' in serialized
    answers.append(answer)
protected = {s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in pre['protected']}
assert protected == pre['protected'], {s:(pre['protected'][s],h) for s,h in protected.items() if h != pre['protected'][s]}
assert (ROOT/'adoption_claim.json').exists() == pre['claim_present']
for n,b in [(66164,1795565329.35038),(6864,1795565396.2780583)]:
    assert psutil.Process(n).create_time() == b
# Original app tunnel remains gated even without official --app-tunnel flag.
try:
    response = urllib.request.urlopen('http://127.0.0.1:18840/api/state',timeout=10)
except urllib.error.HTTPError as exc:
    gate_status = exc.code
else:
    gate_status = response.status
assert gate_status in (401,403)
post = {'verified_at':time.time(),'pid':p.pid,'created':p.create_time(),'public_url':BASE,
        'public_products':len(card['products']),'inquiry_count':len(answers), 'inquiries':answers,
        'protected_sha256':protected,'protected_unchanged':True,'adoption_claim_present':False,
        'original_tunnels_alive':[66164,6864], 'app_gate_status':gate_status,
        'test_denials':gen['test_denials'],'new_process_handle':'proc_7a55b98919ff'}
(OUT/'post.json').write_text(json.dumps(post,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in post.items() if k not in ('inquiries','protected_sha256')},indent=2))
