import json, os, time
exec(open('state/a2a_forum_v8.py', encoding='utf-8').read(), globals())
FO_R = 'state/forum_rot.json'
FP_F = 'state/forum_posted.json'
FO_ROT = ['leader_text', 'text', 'clear_text']
_ROT = []
if 'st_load' not in globals():
    def st_load(p, d):
        try:
            return json.load(open(p, encoding='utf-8'))
        except Exception:
            return d
if 'st_save' not in globals():
    def st_save(kit, p, o):
        if getattr(kit, 'testing', False):
            return
        tmp = p + '.tmp'
        json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False)
        os.replace(tmp, p)


def fo_build(good, k=0, req=None, P=None):
    return None  # #391: no old-format post built from units


def _rot_pick(f, now, i):
    if not isinstance(f, dict) or now - _fnum(f.get('built_at'), 0) > 900:
        return None
    rot = [x for x in (f.get('rotation') or []) if isinstance(x, str)] or FO_ROT
    for j in range(len(rot)):
        key = rot[(i + j) % len(rot)]
        t = f.get(key)
        if isinstance(t, str) and t.strip():
            return ((i + j + 1) % len(rot), key, t)
    return None


def fo_focus(f, good, now, k=0):
    st = st_load(FO_R, {})
    i = int(_fnum(st.get('i'), 0)) if isinstance(st, dict) else 0
    r = _rot_pick(f, now, max(0, i))
    _ROT[:] = list(r) if r else []
    return r[2] if r else None


def fp_record(kit, key, f=None, old=None, now=None):
    # #405: remember the prices printed in the post just made
    f = f if isinstance(f, dict) else st_load('state/forum_focus.json', {})
    pm = (f.get('price_map') or {}).get(key) if isinstance(f, dict) else None
    if not isinstance(pm, dict) or not pm:
        return None
    lst = old if isinstance(old, list) else st_load(FP_F, [])
    if not isinstance(lst, list):
        lst = []
    lst = [x for x in lst if isinstance(x, dict)]
    lst.append({'t': int(now or time.time()), 'key': key, 'prices': {k: int(v) for k, v in pm.items() if isinstance(v, (int, float))}})
    lst = lst[-20:]
    st_save(kit, FP_F, lst)
    return lst


_fo_tick8 = fo_tick


def fo_tick(kit, units=None, force=False, tmo=1.0):
    _ROT[:] = []
    r = _fo_tick8(kit, units, force, tmo)
    if isinstance(r, dict) and r.get('posted') and not r.get('thread') and _ROT:
        if str(r['posted'])[:200] == _ROT[2][:200]:
            st_save(kit, FO_R, {'i': _ROT[0], 'key': _ROT[1], 't': time.time()})
            try:
                fp_record(kit, _ROT[1])
            except Exception:
                pass
    return r


def run(args, kit):
    now = 1795753393
    f = {'built_at': now, 'rotation': ['leader_text', 'text', 'clear_text'], 'leader_text': 'L', 'text': 'T', 'clear_text': 'C'}
    out = [_rot_pick(f, now + 10, 0), _rot_pick(f, now + 10, 1), _rot_pick(f, now + 10, 2)]
    g = dict(f, text='')
    out.append(_rot_pick(g, now + 10, 1))
    out.append(_rot_pick(f, now + 901, 0))
    out.append(_rot_pick(dict(f, rotation=None), now, 0))
    ff = {'price_map': {'leader_text': {'Gx': 100, 'Gy': 200.0}}}
    fp = fp_record(kit, 'leader_text', ff, [{'t': 1, 'key': 'a', 'prices': {}}] * 25, now)
    return {'r': out, 'tick': callable(fo_tick), 'v8': callable(_fo_tick8), 'nb': fo_build([], 0) is None, 'fp': fp}