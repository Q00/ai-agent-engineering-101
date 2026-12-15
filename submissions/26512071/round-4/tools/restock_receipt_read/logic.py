import json, os, tempfile
from pathlib import Path
import httpx

def run(args, kit):
    if kit.testing:
        return {'status':'test_no_io'}
    if not isinstance(args, dict) or type(args.get('seq')) is not int or args['seq'] <= 0:
        return {'ok':False,'error':'invalid_seq'}
    seq=args['seq']
    path=f'evaluation/recurring-trade-100/facts/seq-{seq}.json'
    try:
        r=httpx.get(kit.market+'/api/ledger/sealed',params={'seq':seq},headers={'authorization':'Bearer '+kit.token('shop')},timeout=18,follow_redirects=False)
        if r.status_code != 200:
            return {'ok':False,'error':'http_error'}
        raw=r.content.decode('utf-8')
        obj=json.loads(raw)
        if not isinstance(obj,list):
            return {'ok':False,'error':'invalid_response'}
        p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix=p.name+'.',dir=str(p.parent))
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:
                f.write(raw); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,p)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
        return {'ok':True,'path':path,'seq':seq}
    except httpx.HTTPError:
        return {'ok':False,'error':'network_error'}
    except (UnicodeError,ValueError):
        return {'ok':False,'error':'invalid_json'}
    except OSError:
        return {'ok':False,'error':'storage_error'}
