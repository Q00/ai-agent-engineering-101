from pathlib import Path
import json

def run(args, kit):
    root = Path('playbook')
    name = args.get('file')
    paths = [root / name] if name else sorted([*root.glob('*.json'), *root.glob('*.md')])
    result = {}
    for path in paths:
        if not path.exists():
            continue
        text = path.read_text(encoding='utf-8')
        if path.suffix == '.json':
            try:
                result[path.name] = json.loads(text)
            except Exception:
                result[path.name] = text
        else:
            result[path.name] = text
    return result
