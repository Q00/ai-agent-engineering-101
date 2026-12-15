def run(args, kit):
    p = 'state/a2a_new_v11.py'
    src = open(p, encoding='utf-8').read()
    if 'NPW_DICT' in src:
        return {'status': 'already'}
    old = "    if s in NPW or w in NPW or s.startswith(NPP) or w.startswith(NPP): return True\n"
    if src.count(old) != 1 or "def _npw(w):\n" not in src:
        return {'status': 'no match'}
    helper = (
        "NPW_DICT = {'t': 0, 'v': set()}\n"
        "def _npwd():\n"
        "    import time as _tm, json as _js\n"
        "    if _tm.time() - NPW_DICT['t'] > 60:\n"
        "        NPW_DICT['t'] = _tm.time()\n"
        "        try:\n"
        "            d = _js.load(open('state/reply_dict.json', encoding='utf-8'))\n"
        "            NPW_DICT['v'] = set(str(x) for x in (d.get('not_product_words') or []))\n"
        "        except Exception:\n"
        "            pass\n"
        "    return NPW_DICT['v']\n"
    )
    new = old.replace("return True", "return True\n    _dd = _npwd()\n    if w in _dd or s in _dd: return True")
    out = src.replace("def _npw(w):\n", helper + "def _npw(w):\n", 1).replace(old, new, 1)
    compile(out, 'x', 'exec')
    if not args.get('apply') or kit.testing:
        return {'status': 'ok dry', 'len': len(out)}
    open('state/a2a_new_v11_bak_580.py', 'w', encoding='utf-8').write(src)
    open('state/a2a_new_v11.py.tmp', 'w', encoding='utf-8').write(out)
    import os
    os.replace('state/a2a_new_v11.py.tmp', p)
    return {'status': 'applied'}