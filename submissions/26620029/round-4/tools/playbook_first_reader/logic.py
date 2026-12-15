from pathlib import Path
import json

def run(args, kit):
    name = args.get('file')
    if not name or not (name.endswith('.json') or name.endswith('.md')):
        return {'error':'file must be .json or .md'}
    base = Path('playbook')
    p = (base / name).resolve()
    if base.resolve() not in p.parents:
        return {'error':'invalid path'}
    if not p.exists():
        return {'error':'not found'}
    text = p.read_text(encoding='utf-8')
    if name.endswith('.json'):
        try:
            obj = json.loads(text)
            if 'key' in args:
                for part in str(args['key']).split('.'):
                    obj = obj[int(part)] if isinstance(obj,list) else obj[part]
            return obj
        except Exception:
            return {'raw':text}
    start = args.get('start')
    if start is not None:
        lines = text.splitlines()
        text = '\n'.join(lines[int(start):])
    return {'file':name,'content':text}