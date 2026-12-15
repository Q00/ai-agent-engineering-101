from pathlib import Path
import json

def run(args, kit):
    root = Path('playbook')
    wanted = args.get('file')
    paths = [root / wanted] if wanted else sorted(list(root.glob('*.json')) + list(root.glob('*.md')))
    out = {}
    for p in paths:
        if p.exists() and p.is_file():
            try:
                out[str(p)] = json.loads(p.read_text()) if p.suffix == '.json' else p.read_text()
            except Exception as e:
                out[str(p)] = {'error': str(e)}
    return out
