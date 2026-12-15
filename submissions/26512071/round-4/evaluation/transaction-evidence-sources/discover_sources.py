"""Read-only official-source archaeology; never execute downloaded source."""
import ast
import datetime
import hashlib
import html
import json
from pathlib import Path
import re
import subprocess
import urllib.request

ROOT=Path(__file__).resolve().parent
SHA='edddee6d96d234c2e87b464851e58a0634f15c30'
source=ROOT/'ai-agent-engineering-101__week-13-en.html'
text=source.read_text(encoding='utf-8')
block=re.search(r'<span class="file">mock_payment.py</span><pre>(.*?)</pre>',text,re.S).group(1)
code=html.unescape(re.sub(r'<[^>]*>','',block))
(ROOT/'official_w13_mock_payment.reference.txt').write_text(code,encoding='utf-8')
tree=ast.parse(code)
keys=None
for node in ast.walk(tree):
    if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='receipt' for t in node.targets) and isinstance(node.value,ast.Dict):
        keys=[ast.literal_eval(k) for k in node.value.keys]
shape={'provenance':f'https://github.com/Q00/ai-agent-engineering-101/blob/{SHA}/week-13-en.html#L713-L735',
       'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
       'schema':'meshkit.transaction-event/v1','declared_keys':keys+['platform_auth_tag'],
       'event':'settled','event_id_field':None,
       'hash_algorithm':'sha256(canonical(contract.body))',
       'canonical':'json.dumps(sort_keys=True,separators=(comma,colon),ensure_ascii=False).encode(utf-8)',
       'auth':'HMAC-SHA256 over canonical receipt excluding platform_auth_tag; shared-key authentication only',
       'classification':'Extracted from official executable lecture example; NOT published formal JSON Schema; amounts integer-only in our subset'}
(ROOT/'official_event_shape.json').write_text(json.dumps(shape,indent=2),encoding='utf-8')
history=[]
for path in ['week-07.html','week-11.html']:
    commits=json.loads(subprocess.check_output(['gh','api',f'repos/Q00/ai-agent-engineering-101/commits?path={path}&per_page=100']))
    for commit in commits:
        sha=commit['sha']; url=f'https://raw.githubusercontent.com/Q00/ai-agent-engineering-101/{sha}/{path}'
        try:
            raw=urllib.request.urlopen(url,timeout=30).read()
            content=raw.decode('utf-8')
            history.append({'path':path,'sha':sha,'url':url,'sha256':hashlib.sha256(raw).hexdigest(),
                            'transaction_contract_literal_found':'meshkit.transaction-contract/v1' in content,
                            'transaction_event_literal_found':'meshkit.transaction-event/v1' in content,
                            'date':commit['commit']['author']['date']})
        except Exception as exc:
            history.append({'path':path,'sha':sha,'url':url,'error':type(exc).__name__})
(ROOT/'history-search.json').write_text(json.dumps({'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'searched':history},indent=2),encoding='utf-8')
print(json.dumps({'shape':shape,'historical_versions_scanned':len(history),'literal_hits':[r for r in history if r.get('transaction_contract_literal_found') or r.get('transaction_event_literal_found')],'errors':[r for r in history if 'error' in r]},indent=2))
