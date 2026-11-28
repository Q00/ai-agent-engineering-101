import httpx
def run(args,kit):
 s=httpx.get(kit.market+'/ROUND4.md',timeout=20).text
 lines=s.splitlines(); inds=[i for i,x in enumerate(lines) if 'ledger/sealed' in x or 'ledger' in x.lower() and ('GET' in x or 'cost' in x.lower())]
 return {'excerpts':['\n'.join(lines[max(0,i-3):i+5]) for i in inds][:30]}
