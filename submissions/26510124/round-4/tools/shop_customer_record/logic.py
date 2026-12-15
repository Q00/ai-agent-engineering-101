import json
from pathlib import Path
def run(a,k):
 event=a.get('event_id'); sku=a.get('sku'); text=a.get('text')
 if not all(isinstance(x,str) and x and len(x)<=500 for x in (event,text)) or not isinstance(sku,str) or len(sku)>500: return {'ok':False,'error':'invalid'}
 p=Path('state/shop/customers/requests.json'); p.parent.mkdir(parents=True,exist_ok=True)
 try: data=json.loads(p.read_text()) if p.exists() else {}
 except Exception: return {'ok':False,'error':'invalid_history'}
 if not isinstance(data,dict): return {'ok':False,'error':'invalid_history'}
 if event in data: return {'ok':True,'duplicate':True}
 data[event]={'sku':sku or None,'request':text,'identity_verified':False,'payment_authorized':False}
 p.write_text(json.dumps(data,ensure_ascii=False)); return {'ok':True,'duplicate':False}
