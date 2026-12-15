from pathlib import Path
import json

def run(args, kit):
    root = Path('.') / 'playbook'
    wanted = []
    file_arg = args.get('file') if isinstance(args, dict) else None
    if file_arg:
        p = root / file_arg
        if p.exists() and p.suffix in ('.json', '.md'):
            wanted = [p]
    else:
        wanted = sorted([p for p in root.glob('*.json')] + [p for p in root.glob('*.md')])
    out = {}
    for p in wanted:
        text = p.read_text(encoding='utf-8')
        if p.suffix == '.json':
            try:
                out[str(p)] = json.loads(text)
            except Exception:
                out[str(p)] = text
        else:
            out[str(p)] = text
    return out
