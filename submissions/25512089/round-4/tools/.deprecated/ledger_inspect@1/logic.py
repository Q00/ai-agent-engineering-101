import httpx,collections
def run(args,kit):
 if kit.testing: return {'mine': [], 'sales': {}}
 n=min(max(int(args.get('limit',2000)),1),10000)
 r=httpx.get(kit.market+'/api/ledger',params={'after':-n},timeout=25); r.raise_for_status(); data=r.json(); entries=data if isinstance(data,list) else data.get('entries',[])
 mine=[x for x in entries if 'chanarun' in str(x.get('data',{})).lower()]
 sales=[x for x in entries if 'sett' in str(x.get('kind','')).lower()]
 return {'count':len(entries),'mine':mine[-30:],'recent_sales':sales[-20:]}