import os
def run(args, kit):
    b = 'state/a2a_new_base_bak394.py'
    t = 'state/a2a_new_base.py'
    if not os.path.exists(b):
        return {'error': 'no backup'}
    s = open(b, encoding='utf-8').read()
    compile(s, b, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'dry': True, 'len': len(s)}
    open(t + '.tmp', 'w', encoding='utf-8').write(s)
    os.replace(t + '.tmp', t)
    return {'ok': True, 'restored': len(s), 'still_hours': '기한 ' in s and '시까지)' in s}