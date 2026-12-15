from pathlib import Path
import json

def run(args, kit):
    root = Path('playbook')
    wanted = args.get('file')
    out = {}
    paths = [root / wanted] if wanted else sorted(list(root.glob('*.json')) + list(root.glob('*.md')))
    for p in paths:
        if p.exists() and p.is_file():
            text = p.read_text(encoding='utf-8')
            if p.suffix == '.json':
                try:
                    out[str(p)] = json.loads(text)
                except Exception:
                    out[str(p)] = text
            else:
                out[str(p)] = text
    return out
