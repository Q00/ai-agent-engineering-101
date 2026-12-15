import httpx,json
from pathlib import Path
def run(args,kit):
 out={}
 try:
  r=httpx.get(kit.market.rstrip('/')+'/api/board',timeout=10); out['board_status']=r.status_code
  b=r.json(); shops=b.get('shops',[]); out['our_rank']=next(({'name':x.get('name'),'rank':x.get('rank')} for x in shops if x.get('name')==kit.name),None); out['leaders']=[{'name':x.get('name'),'rank':x.get('rank')} for x in shops[:3]]
 except Exception as e: out['board_error']=str(e)
 try: out['objective']=json.loads(Path('app/objective-status.json').read_text(encoding='utf-8'))
 except Exception as e: out['objective_error']=str(e)
 return out