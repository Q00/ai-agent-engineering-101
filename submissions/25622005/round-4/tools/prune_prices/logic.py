import json,httpx,os

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status()
 ids={x['unit'] for x in r.json()['units']}
 with open('prices.json',encoding='utf-8') as f: old=json.load(f)
 new=[x for x in old if x.get('unit') in ids]
 if len(old)!=len(new):
  with open('prices.json','w',encoding='utf-8') as f: json.dump(new,f,ensure_ascii=False,indent=2)
 return {'removed':len(old)-len(new),'remaining':len(new)}