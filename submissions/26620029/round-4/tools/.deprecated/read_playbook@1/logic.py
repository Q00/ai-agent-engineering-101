import json, pathlib

def run(args, kit):
    name = pathlib.Path(args.get('file','README.md')).name
    if name not in {'README.md','forge_hints.md','safety.json','skus.json','bundles.json','promo_draw.md'}:
        raise ValueError('file not allowed')
    p = pathlib.Path('playbook') / name
    text = p.read_text(encoding='utf-8')
    if p.suffix == '.json' and args.get('key'):
        return json.loads(text).get(args['key'])
    s = int(args.get('start',0))
    return {'file':p.name,'text':text[s:s+6000],'more':len(text)>s+6000}
