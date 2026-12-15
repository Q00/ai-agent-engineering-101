from pathlib import Path
import json

def run(args, kit):
    rel=args.get('file','')
    root=(Path.cwd()/'playbook').resolve()
    p=(root/rel).resolve()
    if root not in p.parents or not p.is_file():
        return {'error':'invalid_or_missing_file','file':rel}
    text=p.read_text(encoding='utf-8')
    if p.suffix=='.json':
        value=json.loads(text)
        if args.get('key') is not None:
            for part in str(args['key']).split('.'):
                value=value[int(part)] if isinstance(value,list) else value[part]
        return {'file':rel,'content':value}
    start=int(args.get('start',0))
    return {'file':rel,'content':text[start:]}
