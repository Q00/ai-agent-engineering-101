import os, shutil

def run(args, kit):
    p = 'state/a2a_new_v11.py'
    src = open(p, encoding='utf-8').read()
    BS = chr(92)
    o1 = "            e = _t(u.get('expires_at'))\n"
    n1 = ("            e = u.get('expires_at')\n"
          "            if isinstance(e, (int, float)):\n                e = float(e)\n"
          "            elif e:\n                try:\n                    import datetime as _dt\n"
          "                    _d = _dt.datetime.fromisoformat(str(e).replace('Z', '+00:00'))\n"
          "                    if _d.tzinfo is None:\n                        _d = _d.replace(tzinfo=_dt.timezone.utc)\n"
          "                    e = _d.timestamp()\n                except Exception:\n                    e = None\n"
          "            else:\n                e = None\n")
    o3 = "if not any(_hit(u, text) for u in allu):"
    pat = "r'C" + BS + "s*등급|C" + BS + "s*급|등급|떨이|처분|1원|상품|물건|목록'"
    n3 = "if not any(_hit(u, re.sub(" + pat + ", '', text)) for u in allu):"
    i = src.find('def _list551')
    if i < 0 or o1 not in src or o3 not in src:
        return {'ok': False, 'why': 'pattern missing', 'i': i, 'o1': o1 in src, 'o3': o3 in src}
    head, tail = src[:i], src[i:]
    o2 = "    except Exception:\n        return None"
    j = tail.rfind(o2)
    if j < 0:
        return {'ok': False, 'why': 'except missing'}
    tail = tail[:j] + "    except Exception as _ex:\n        print('list551 error', repr(_ex))\n        return None" + tail[j + len(o2):]
    tail = tail.replace(o1, n1, 1)
    head = head.replace(o3, n3, 1)
    new = head + tail
    compile(new, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False, 'len': len(new)}
    shutil.copyfile(p, 'state/a2a_new_v11_bak_551c.py')
    open(p + '.tmp', 'w', encoding='utf-8').write(new)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True, 'len': len(new)}
