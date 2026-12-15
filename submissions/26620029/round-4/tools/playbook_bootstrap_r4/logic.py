from pathlib import Path
import json

def run(args, kit):
    root=Path('.')/'playbook'
    wanted=args.get('file')
    files=[root/wanted] if wanted else sorted(list(root.glob('*.json'))+list(root.glob('*.md')))
    out={}
    for p in files:
        if p.exists() and p.suffix.lower() in ('.json','.md'):
            text=p.read_text(encoding='utf-8')
            if p.suffix=='.json':
                try: out[str(p.relative_to('.'))]=json.loads(text)
                except Exception: out[str(p.relative_to('.'))]=text
            else: out[str(p.relative_to('.'))]=text
    return out
