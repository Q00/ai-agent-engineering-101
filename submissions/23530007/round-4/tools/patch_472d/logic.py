import re
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if '#472d' in s:
        return {'ok': True, 'note': 'already'}
    old = "        if r.get('data'):\n            found = [m.group(1) for m in MSL"
    if s.count(old) != 1:
        return {'ok': False, 'err': 'anchor %d' % s.count(old)}
    new = ("        if r.get('data') and '같은 종류로 이것이' in str(r.get('reply') or ''):  #472d\n"
           "            _h = str(r.get('reply')).split('찾으시는 건 지금 없지만')[0].strip()\n"
           "            if _h.startswith('죄송해요'):\n"
           "                return {'reply': _h, 'state': 'input_required'}\n") + old
    t = s.replace(old, new)
    compile(t, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_472d.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(t)
        import os
        os.replace(p + '.tmp', p)
        return {'ok': True, 'applied': True}
    return {'ok': True, 'applied': False}