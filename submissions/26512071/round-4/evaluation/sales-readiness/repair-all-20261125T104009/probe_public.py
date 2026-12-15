"""Read-only public selling-path probes; never purchase or expose checkout."""
from pathlib import Path
import urllib.request,json,uuid,hashlib
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).parent
BASE='https://priced-expressed-glossary-starts.trycloudflare.com'
paths=[ROOT/'checkout_state_v3.json',ROOT/'adoption_claim.json',ROOT/'.kit/gas_budget_guard.sqlite3']
def protected():return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None for p in paths}
before=protected()
card=json.load(urllib.request.urlopen(BASE+'/.well-known/agent-card.json',timeout=25))
assert len(card.get('products',[]))==1,{'public_products':card.get('products'), 'description':card.get('description')}
assert '판매 일시 중지' not in card['description']
url=card['supportedInterfaces'][0]['url'];answers=[]
for text in ['무엇을 파나요?','키친타올 걸이 가격 알려주세요','G0026722f 가격만 문의합니다. 구매하지 않습니다']:
 body={'jsonrpc':'2.0','id':uuid.uuid4().hex,'method':'SendMessage','params':{'message':{'messageId':uuid.uuid4().hex,'role':'ROLE_USER','parts':[{'text':text}]}}}
 req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','A2A-Version':'1.0'})
 with urllib.request.urlopen(req,timeout=40) as r:answer=json.load(r)
 serialized=json.dumps(answer,ensure_ascii=False)
 assert 'checkout_jwt' not in serialized and 'eyJhbGci' not in serialized,'inquiry_authority_leak'
 assert '4500' in serialized and 'G0026722f' in serialized,answer
 assert 'available' in serialized,answer
 answers.append({'text':text,'response':answer})
after=protected();assert before==after,(before,after)
result={'public_url':BASE,'card':card,'inquiries':answers,'protected_unchanged':before}
(OUT/'public-readback.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'public_products':len(card['products']),'inquiry_count':len(answers),'no_jwt':True,'protected_unchanged':True,'url':BASE},indent=2))
