from pathlib import Path
import json

def run(args, kit):
    root = Path('.') / 'playbook'
    requested = args.get('file') if isinstance(args, dict) else None
    paths = [root / requested] if requested else sorted(list(root.glob('*.json')) + list(root.glob('*.md')))
    out = {}
    for p in paths:
        if p.exists() and p.is_file() and p.suffix in ('.json', '.md'):
            text = p.read_text(encoding='utf-8')
            if p.suffix == '.json':
                try:
                    out[str(p)] = json.loads(text)
                except Exception:
                    out[str(p)] = text
            else:
                out[str(p)] = text
    return out
