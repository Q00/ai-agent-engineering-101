"""Bounded authorized Terra access probe; no market/wallet or global auth edits."""
from pathlib import Path
import json, time, uuid, hashlib, urllib.request, urllib.error, winreg
from datetime import datetime, timezone
from run_model_eval import Budget
HERE=Path(__file__).resolve().parent

def main():
    run=HERE/'runs'/('TERRA-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    run.mkdir()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,'Environment') as reg:
        key=winreg.QueryValueEx(reg,'OPENAI_API_KEY')[0]
    payload={'model':'gpt-6.1-terra','messages':[{'role':'user','content':'Reply with exactly {"action":"sleep"}.'}],'max_completion_tokens':256,'reasoning_effort':'none'}
    n=Budget(run/'budget.json',24).reserve(len(json.dumps(payload).encode()),256)
    (run/'probe-request.json').write_text(json.dumps(payload,indent=2))
    req=urllib.request.Request('https://api.openai.com/v1/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    t=time.monotonic()
    result={'request':n,'endpoint':req.full_url,'configured_model':payload['model']}
    try:
        with urllib.request.urlopen(req,timeout=90) as r:
            raw=r.read(); result['http_status']=r.status
        obj=json.loads(raw)
        (run/'probe-response.json').write_text(json.dumps(obj,indent=2))
        result.update(status='PASS',returned_model=obj.get('model'),usage=obj.get('usage'),content=obj['choices'][0]['message'].get('content'))
    except Exception as exc:
        result.update(status='BLOCKED',error_type=type(exc).__name__,http_status=getattr(exc,'code',None))
        if isinstance(exc,urllib.error.HTTPError): result['error_body']=exc.read().decode(errors='replace').replace(key,'[REDACTED]')
    result['seconds']=time.monotonic()-t
    result['source_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    (run/'probe-result.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({'run':str(run),**result},indent=2))
    return 0 if result['status']=='PASS' else 1
if __name__=='__main__': raise SystemExit(main())
