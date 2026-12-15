"""One authorized original-Model parameter probe, same shared budget."""
from pathlib import Path
import json, os, sys, time, io, winreg
from unittest.mock import patch
import run_model_eval as e

def main():
    run=Path(sys.argv[1]).resolve()
    if (run/'kit-compatibility.json').exists(): raise SystemExit('Already tested; no duplicate request')
    sys.path.insert(0,str(e.REPO/'scripts/round4'))
    import agent_kit as kit
    cfg=json.loads((e.ROOT/'agent.json').read_text())
    cfg['llm']['model']='gpt-6.1-terra'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,'Environment') as reg: key=winreg.QueryValueEx(reg,'OPENAI_API_KEY')[0]
    # Construct original Model under an isolated in-memory env, no child tools.
    with patch.dict(os.environ,{'OPENAI_API_KEY':key},clear=True): model=kit.Model(cfg)
    messages=[{'role':'user','content':'Reply with exactly {"action":"sleep"}.'}]
    n=e.Budget(run/'budget.json',24).reserve(len(json.dumps(messages).encode()),4000)
    real=kit.urllib.request.urlopen
    def observed(req,*a,**kw):
        (run/'kit-compat-request.json').write_bytes(req.data)
        with real(req,*a,**kw) as r: raw=r.read()
        (run/'kit-compat-response.json').write_bytes(raw)
        return io.BytesIO(raw)
    t=time.monotonic(); result={'request':n,'unmodified_official_Model':True}
    try:
        with patch.object(kit.urllib.request,'urlopen',observed): out=model.complete(messages,max_tokens=4000,timeout=90)
        result.update(status='PASS',content=out)
    except Exception as exc:
        result.update(status='BLOCKED',error_type=type(exc).__name__,http_status=getattr(exc,'code',None))
        if hasattr(exc,'read'): result['error_body']=exc.read().decode(errors='replace').replace(key,'[REDACTED]')
    result['seconds']=time.monotonic()-t
    (run/'kit-compatibility.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
if __name__=='__main__': main()
