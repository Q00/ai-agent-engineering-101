"""Reproducible offline verification; never calls a provider or market."""
from pathlib import Path
import importlib
import json
import os
import re
import subprocess
import sys
import market_runtime

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
LOGS = ROOT/'logs'
LOGS.mkdir(exist_ok=True)

def run(name, argv):
    p = subprocess.run(argv, cwd=REPO, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
    (LOGS/name).write_text('$ '+ ' '.join(str(x) for x in argv)+'\n'+p.stdout+p.stderr+'\nexit_code='+str(p.returncode)+'\n',encoding='utf-8')
    print(name, 'exit_code='+str(p.returncode))
    if p.returncode:
        raise SystemExit(p.returncode)

run('install.log', ['uv','pip','install','--python',sys.executable,'-r',str(ROOT/'requirements.lock.txt')])
run('offline-tests.log', [sys.executable,'-m','unittest','discover','-s',str(ROOT),'-p','test_readiness.py','-v'])
run('cloudflared.log', ['cloudflared','--version'])
run('shared-kit-integrity.log',['git','diff','--exit-code','48195af332f3a4d35cc8b43782b993483a627bb0','--','scripts','AGENTS.md','CLAUDE.md','weeks'])
sys.path.insert(0,str(REPO/'scripts'/'round4'))
for module in ('agent_kit','miniapp','forge_runner','maroo','a2a','uvicorn','httpx','eth_account','coincurve'):
    importlib.import_module(module)

selected = market_runtime.describe(json.loads((ROOT/'agent.json').read_text(encoding='utf-8')))

status = {'python':sys.version,'executable':sys.executable,'kit':'v5.1','upstream_commit':'48195af332f3a4d35cc8b43782b993483a627bb0',
          'imports':'PASS','model_configured':selected,'model_generation_verified':False,
          'wallets_created_by_this_check':False,'market_run_by_this_check':False}
(LOGS/'environment.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
page=(ROOT/'app'/'index.html').read_text(encoding='utf-8')
scripts=re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',page,re.S)
inline='\n'.join(scripts)
(LOGS/'app-inline.js').write_text(inline,encoding='utf-8')
run('javascript-syntax.log',['node','--check',str(LOGS/'app-inline.js')])
print(json.dumps(status,indent=2))
