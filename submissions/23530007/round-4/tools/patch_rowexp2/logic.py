import os, shutil
def run(args, kit):
    p = 'state/shop_a2a_v30.py'
    s = open(p, encoding='utf-8').read()
    old = "    except Exception:\n        pass\n    return _lexp(whole)\n"
    new = ("    except Exception:\n        pass\n"
           "    try:\n"
           "        _iv = json.load(open('state/a2a_inv.json', encoding='utf-8')).get('inv', {})\n"
           "        _es = [float(u.get('expires_at')) for u in _iv.get('units', []) if str(u.get('sku')) == str(sku) and isinstance(u.get('expires_at'), (int, float)) and u.get('expires_at') > time.time()]\n"
           "        if _es:\n"
           "            from datetime import datetime, timedelta\n"
           "            e = min(_es); h = (e - time.time()) / 3600\n"
           "            k = datetime.utcfromtimestamp(e) + timedelta(hours=9)\n"
           "            rem = ('약 %d분 남음' % max(1, int(h * 60))) if h < 1 else ('약 %d시간 남음' % int(h))\n"
           "            return '%d월 %d일 %d시까지(%s)' % (k.month, k.day, k.hour, rem)\n"
           "    except Exception:\n        pass\n"
           "    return _lexp(whole)\n")
    if s.count(old) != 1:
        return {'ok': False, 'why': 'anchor count %d' % s.count(old)}
    n = s.replace(old, new)
    compile(n, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False}
    shutil.copy(p, 'state/shop_a2a_v30_bak_rowexp2.py')
    open(p + '.tmp', 'w', encoding='utf-8').write(n)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}