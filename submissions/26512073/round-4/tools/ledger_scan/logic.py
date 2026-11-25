import httpx,json
def run(args,kit):
 n=min(500,max(1,int(args.get('n',100))))
 r=httpx.get(kit.market.rstrip('/')+'/api/ledger',params={'after':-n},timeout=8)
 r.raise_for_status()
 rows=r.json()
 match=str(args.get('match','')).casefold()
 return {'kinds':sorted({x['kind'] for x in rows}),'matches':[{k:x[k] for k in ('seq','ts','kind','data')} for x in rows if (not args.get('kind') or x['kind']==args['kind']) and match in json.dumps(x['data'],ensure_ascii=False).casefold()][-15:]}
