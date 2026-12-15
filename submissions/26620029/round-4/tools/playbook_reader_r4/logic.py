from pathlib import Path
import json

def run(args, kit):
    base = Path('.') / 'playbook'
    wanted = args.get('file')
    paths = [base / wanted] if wanted else sorted(list(base.glob('*.json')) + list(base.glob('*.md')))
    out = {}
    for p in paths:
        if p.exists() and p.suffix in ('.json', '.md'):
            text = p.read_text(encoding='utf-8')
            if p.suffix == '.json':
                try: out[p.name] = json.loads(text)
                except Exception: out[p.name] = text
            else: out[p.name] = text
    return {'ok': True, 'files': out}
