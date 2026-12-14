import os, json

def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if '_cj514' in s:
        return {'already': True}
    key = "who = str(globals().get('_WHO') or ''); sku = hit[1].get('sku')\n"
    if s.count(key) != 1:
        return {'error': 'anchor', 'n': s.count(key)}
    ind = ' ' * 8
    add = (ind + 'try:\n'
        + ind + "    _cj514 = json.load(open('state/carry.json', encoding='utf-8'))\n"
        + ind + "    _sk514 = _cj514.get('skus')\n"
        + ind + "    if isinstance(_sk514, list) and time.time() - float(_cj514.get('at')) <= 21600 and sku not in _sk514:\n"
        + ind + "        _w514 = str(hit[0])\n"
        + ind + "        _q514 = chr(51008) if 0xAC00 <= ord(_w514[-1]) <= 0xD7A3 and (ord(_w514[-1]) - 0xAC00) % 28 else chr(45716)\n"
        + ind + "        return '\uc8c4\uc1a1\ud574\uc694, ' + _w514 + _q514 + ' \uc800\ud76c\uac00 \ub4e4\uc5ec\uc624\uc9c0 \uc54a\ub294 \ubb3c\uac74\uc774\uc5d0\uc694.'\n"
        + ind + 'except Exception:\n'
        + ind + '    pass\n')
    i = s.index(key) + len(key)
    n = s[:i] + add + s[i:]
    compile(n, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_514.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(n)
        os.replace(p + '.tmp', p)
        return {'applied': True}
    return {'ok': True, 'would': True}
