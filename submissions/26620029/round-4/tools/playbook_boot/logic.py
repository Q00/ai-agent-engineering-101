from pathlib import Path
import json

def run(args, kit):
    out = {}
    base = Path('.') / 'playbook'
    for p in sorted(base.iterdir()):
        if p.suffix.lower() in ('.json', '.md'):
            try:
                text = p.read_text(encoding='utf-8')
                if p.suffix.lower() == '.json':
                    try:
                        out[p.name] = json.loads(text)
                    except Exception:
                        out[p.name] = text
                else:
                    out[p.name] = text
            except Exception as e:
                out[p.name] = {'error': str(e)}
    return out
