"""Check scope and common credential patterns without printing possible secrets."""
from pathlib import Path
import subprocess
import re
import socket
import json
ROOT=Path(__file__).resolve().parent
REPO=ROOT.parents[2]
paths=subprocess.check_output(['git','diff','--name-only','48195af332f3a4d35cc8b43782b993483a627bb0','HEAD'],cwd=REPO,text=True).splitlines()
assert all(p.startswith('submissions/26512071/round-4/') for p in paths)
patterns=[r'sk-(?:proj-)?[A-Za-z0-9_-]{24,}',r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',r'gh[pousr]_[A-Za-z0-9]{30,}']
hits=[]
for rel in paths:
    path=REPO/rel
    if path.suffix=='.png':
        continue
    text=path.read_text(encoding='utf-8',errors='ignore')
    if any(re.search(p,text) for p in patterns):
        hits.append(rel)
s=socket.socket()
closed=s.connect_ex(('127.0.0.1',18840)) != 0
s.close()
ignored=['shop_wallet.key','buyer_wallet.key','.kit/app.key','meshkit.json','.venv/Scripts/python.exe','.env','legacy.pem']
for relative in ignored:
    p=subprocess.run(['git','check-ignore','-q',str(ROOT/relative)],cwd=REPO)
    assert p.returncode==0,relative
report={'changed_file_count':len(paths),'only_student_round4':True,'common_credential_pattern_files':len(hits),'preview_port_18840_closed':closed,'ignored_sensitive_paths':ignored,'note':'pattern scan is not a proof against every possible secret'}
print(json.dumps(report,indent=2))
assert not hits
assert closed
