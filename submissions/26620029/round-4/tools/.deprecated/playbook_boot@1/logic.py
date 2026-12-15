from pathlib import Path
import json

def run(args, kit):
    root=Path('.')/'playbook'
    out={}
    for p in sorted(root.iterdir()):
        if p.suffix in ('.json','.md'):
            try:
                out[p.name]=json.loads(p.read_text()) if p.suffix=='.json' else p.read_text()
            except Exception as e:
                out[p.name]={'error':str(e)}
    return out
