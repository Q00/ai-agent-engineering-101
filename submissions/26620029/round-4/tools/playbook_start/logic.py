from pathlib import Path
import json

def run(args, kit):
    root=Path('playbook')
    files=[]
    for pat in ('*.json','*.md'):
        files.extend(sorted(root.glob(pat)))
    wanted=args.get('file')
    if wanted:
        files=[root/wanted]
    out={}
    for p in files:
        if p.exists():
            text=p.read_text()
            if p.suffix=='.json':
                try: out[str(p)]=json.loads(text)
                except Exception: out[str(p)]=text
            else: out[str(p)]=text
    return out
