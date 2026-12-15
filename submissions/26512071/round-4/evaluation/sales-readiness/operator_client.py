"""Owned operator transport. Reads access key in memory; never prints it."""
from pathlib import Path
import json, urllib.request, argparse
ROOT=Path(__file__).resolve().parents[2]
def request(path, body=None, timeout=135):
    key=(ROOT/'.kit/app.key').read_text(encoding='utf-8').strip()
    req=urllib.request.Request('http://127.0.0.1:18840'+path,
        data=None if body is None else json.dumps(body,ensure_ascii=False).encode(),
        headers={'Cookie':'miniapp_access='+key,'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=timeout) as r: return json.load(r)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('instruction');p.add_argument('response');a=p.parse_args()
    text=Path(a.instruction).read_text(encoding='utf-8');assert len(text)<=1500
    out=request('/api/chat',{'user':'operator','text':text})
    Path(a.response).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(out,ensure_ascii=True))
