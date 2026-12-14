import os

def run(args, kit):
    p=args.get('path','pilot_reference/')
    if os.path.isabs(p) or '..' in p or not p.startswith('pilot_reference/'):
        return {'error':'invalid path'}
    if os.path.isdir(p):
        return {'path':p,'entries':sorted(os.listdir(p))}
    if not os.path.isfile(p):
        return {'error':'not found'}
    with open(p,'r',encoding='utf-8') as f:
        return {'path':p,'text':f.read()}
