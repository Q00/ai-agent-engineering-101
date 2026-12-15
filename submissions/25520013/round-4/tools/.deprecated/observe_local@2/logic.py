import json
from pathlib import Path
def run(args,kit):
    out={}
    for name in ['refund_check','refunds_approved']:
        p=Path('data/'+name+'.json')
        try: out[name]={'mtime':p.stat().st_mtime,'data':json.loads(p.read_text())}
        except (OSError,ValueError) as e: out[name]={'error':str(e)}
    return out
