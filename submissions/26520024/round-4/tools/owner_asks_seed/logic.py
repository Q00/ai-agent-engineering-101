import json, os

PATH = 'owner_asks.json'
SKU = 'G08f8a849'

def default_rows():
    return {'A': 18300, 'B': 17900, 'C': {'ask': 12500, 'haggle_min': 12500}}

def load_file():
    # returns (obj, status) status: 'missing' | 'bad' | 'ok'
    if not os.path.exists(PATH):
        return None, 'missing'
    try:
        with open(PATH, 'r', encoding='utf-8') as f:
            return json.load(f), 'ok'
    except Exception:
        return None, 'bad'

def save_file(obj):
    tmp = PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.flush()
        try:
            os.fsync(f.fileno())
        except Exception:
            pass
    os.replace(tmp, PATH)

BAD_PATH = PATH + '.bad'

def backup_bad():
    # copy the unparseable file aside so the owner's other values can be recovered
    try:
        with open(PATH, 'rb') as f:
            raw = f.read()
        with open(BAD_PATH, 'wb') as f:
            f.write(raw)
        return True
    except Exception:
        return False

def _grade_ok(v):
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return v > 0
    if isinstance(v, dict):
        a = v.get('ask')
        return isinstance(a, (int, float)) and not isinstance(a, bool) and a > 0
    return False

def run(args, kit):
    try:
        g = globals()
        obj, status = g['load_file']()
        written = False
        reason = 'valid'
        if status != 'ok' or not isinstance(obj, dict):
            if status != 'missing':
                g['backup_bad']()
            obj = {SKU: default_rows()}
            reason = 'missing' if status == 'missing' else 'unparseable (backup owner_asks.json.bad)'
            g['save_file'](obj)
            written = True
        elif not isinstance(obj.get(SKU, {}), dict):
            obj[SKU] = default_rows()
            reason = 'replaced non-dict rice rows'
            g['save_file'](obj)
            written = True
        else:
            rows = obj.get(SKU)
            if rows is None:
                rows = {}
            added = []
            d = default_rows()
            for gr in ('A', 'B', 'C'):
                if gr not in rows or not _grade_ok(rows.get(gr)):
                    if gr in rows and rows.get(gr) is not None and not _grade_ok(rows.get(gr)):
                        pass
                    rows[gr] = d[gr]
                    added.append(gr)
            if added:
                obj[SKU] = rows
                g['save_file'](obj)
                written = True
                reason = 'added ' + ','.join(added)
        back, st2 = g['load_file']()
        if st2 != 'ok':
            return {'ok': False, 'written': written, 'error': 'read back failed: ' + st2}
        rows = back.get(SKU, {}) if isinstance(back, dict) else {}
        ok = all(_grade_ok(rows.get(gr)) for gr in ('A', 'B', 'C'))
        return {'ok': ok, 'written': written, 'reason': reason, 'content': back}
    except Exception as e:
        return {'ok': False, 'written': False, 'error': '%s: %s' % (type(e).__name__, e)}
