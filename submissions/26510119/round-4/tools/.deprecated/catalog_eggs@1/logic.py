import httpx
def run(args, kit):
 r=httpx.get(kit.market+'/api/catalog',timeout=25); r.raise_for_status(); data=r.json(); rows=data if isinstance(data,list) else data.get('items',data.get('catalog',[])); return {'eggs':[x for x in rows if '계란' in str(x.get('category','')) or '계란' in str(x.get('name','')) or '등급란' in str(x.get('name',''))]}
