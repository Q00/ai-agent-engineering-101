import json
from pathlib import Path

def run(args, kit):
    out={}
    for name in ['look','stock','prices','refund_check','refunds_approved','forum_notices']:
        p=Path('data/'+name+'.json')
        try:
            v=json.loads(p.read_text())
            out[name]={'mtime':p.stat().st_mtime,'data':v}
        except (OSError, ValueError) as e:
            out[name]={'error':str(e)}
    return out
