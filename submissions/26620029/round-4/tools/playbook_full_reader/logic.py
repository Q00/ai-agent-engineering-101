from pathlib import Path
import json

def run(args, kit):
    root = Path('.') / 'playbook'
    out = {}
    if not root.exists():
        return {'error':'playbook directory not found'}
    for p in sorted(root.rglob('*')):
        if p.is_file() and p.suffix.lower() in {'.json','.md','.yaml','.yml','.py'}:
            rel = str(p.relative_to(root))
            try:
                text = p.read_text(encoding='utf-8')
                if p.suffix.lower() == '.json':
                    try: out[rel] = json.loads(text)
                    except Exception: out[rel] = text
                else:
                    out[rel] = text
            except Exception as e:
                out[rel] = {'error':str(e)}
    return out
