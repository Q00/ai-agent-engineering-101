from pathlib import Path
import json

def run(args, kit):
    base = Path('playbook')
    wanted = args.get('file')
    paths = [base / wanted] if wanted else sorted(list(base.glob('*.json')) + list(base.glob('*.md')))
    result = {}
    for path in paths:
        if not path.exists() or path.suffix not in ('.json', '.md'):
            continue
        text = path.read_text(encoding='utf-8')
        key = str(path.relative_to(base))
        if path.suffix == '.json':
            try:
                result[key] = json.loads(text)
            except Exception:
                result[key] = text
        else:
            result[key] = text
    return result
