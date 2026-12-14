def run(args, kit):
    import os
    p = 'state/shop_a2a_v50.py'
    src = open(p, encoding='utf-8').read()
    if 'RETRY_NAMED' in src:
        return {'status': 'already'}
    old = "    for c in cand:\n        try:\n            r = ns['run'](dict(args, text=c), kit)\n        except Exception:\n            continue\n        x = r.get('data') if isinstance(r, dict) else None\n        if isinstance(x, dict) and x.get('checkout_jwt') and not x.get('checkouts'):\n            d = x\n            break\n"
    if src.count(old) != 1:
        return {'status': 'no match'}
    new = "    import re as _re\n    RETRY_NAMED = set(_re.findall(r'[가-힣A-Za-z0-9]{2,}', t))\n    for i, c in enumerate(cand):\n        try:\n            r = ns['run'](dict(args, text=c), kit)\n        except Exception:\n            continue\n        x = r.get('data') if isinstance(r, dict) else None\n        if isinstance(x, dict) and x.get('checkout_jwt') and not x.get('checkouts'):\n            if i == 0 and sk and not any(w in str(x.get('name') or '') for w in RETRY_NAMED):\n                continue\n            d = x\n            break\n"
    out = src.replace(old, new, 1)
    compile(out, 'x', 'exec')
    if not args.get('apply') or kit.testing:
        return {'status': 'ok dry', 'len': len(out)}
    open('state/shop_a2a_v50_bak_581.py', 'w', encoding='utf-8').write(src)
    open(p + '.tmp', 'w', encoding='utf-8').write(out)
    os.replace(p + '.tmp', p)
    return {'status': 'applied'}