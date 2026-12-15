import json
from pathlib import Path
import httpx

def run(args, kit):
    if kit.testing:
        return {"status":"test_no_io"}
    results=[]
    for order in ('o-ab31159149dd','o-078658921177'):
        path='evaluation/recurring-trade-100/facts/'+order+'.json'
        row={'order':order,'status':None,'path':None,'keys':[]}
        try:
            r=httpx.get(kit.market+'/api/ledger/sealed',params={'order':order},headers={'authorization':'Bearer '+kit.token('shop')},timeout=18,follow_redirects=False)
            row['status']=r.status_code
            if r.status_code != 200:
                row['error']='http_error'
            else:
                raw=r.content.decode('utf-8')
                obj=json.loads(raw)
                if not isinstance(obj,dict):
                    row['error']='unexpected_json_type'
                else:
                    Path(path).parent.mkdir(parents=True,exist_ok=True)
                    Path(path).write_text(raw,encoding='utf-8')
                    row['path']=path
                    row['keys']=sorted(obj.keys())
        except (httpx.HTTPError, UnicodeError, ValueError, OSError):
            row['error']='network_or_parse_or_storage_error'
        results.append(row)
    return {'results':results}
