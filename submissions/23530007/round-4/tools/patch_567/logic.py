import os
P = 'state/shop_a2a_v50.py'
B = 'state/shop_a2a_v50_bak_567.py'

def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if 'UNMET_HEAD' in src:
        return {'ok': True, 'already': True}
    lines = src.split('\n')
    si = [i for i, l in enumerate(lines) if l.startswith('SADH = ')]
    ei = [i for i, l in enumerate(lines) if l == '    else:' and i + 1 < len(lines) and lines[i + 1].startswith('        head = ') and '% word' in lines[i + 1] and 'cut' in lines[i + 1]]
    ri = [i for i, l in enumerate(lines) if l == "    return dict(r, reply=head + '\\n' + text)"]
    if len(si) != 1 or len(ei) != 1 or len(ri) != 1:
        return {'ok': False, 'si': si, 'ei': ei, 'ri': ri}
    lines[ei[0] + 1] = '        head = UNMET_HEAD'
    lines[ri[0]] = "    return dict(r, reply=(head + '\\n' + text) if head else text)"
    lines.insert(si[0] + 1, "UNMET_HEAD = ''")
    new = '\n'.join(lines)
    compile(new, P, 'exec')
    ns = {}
    exec(new, ns)
    out = {'ok': ns.get('UNMET_HEAD') == ''}
    if not out['ok'] or not args.get('apply') or kit.testing:
        out['written'] = False
        return out
    open(B, 'w', encoding='utf-8').write(src)
    t = P + '.tmp'
    open(t, 'w', encoding='utf-8').write(new)
    os.replace(t, P)
    out['written'] = True
    return out
