import json, datetime, re

OWNER_PRICED = ('G00327e80', 'G000f6cda')

def _sku_ok(s):
    return isinstance(s, str) and re.fullmatch(r'G[0-9a-f]{8}', s) is not None and s not in OWNER_PRICED

def _kst():
    tz = datetime.timezone(datetime.timedelta(hours=9))
    return datetime.datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S KST')

def _load(path):
    try:
        with open(path, encoding='utf-8') as f:
            s = f.read()
    except FileNotFoundError:
        return {}
    if not s.strip():
        return {}
    d = json.loads(s)
    if not isinstance(d, dict):
        raise ValueError('tuning is not an object')
    if not isinstance(d.get('sku_factor', {}), dict):
        raise ValueError('sku_factor is not an object')
    return d

def _save(path, d):
    s = json.dumps(d, ensure_ascii=False, sort_keys=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(s)

def _factor(v, lo=0.90):
    if isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if lo <= x <= 1.05 else None

def _err(m):
    return json.dumps({'ok': False, 'error': m})

def run(args, kit):
    testing = getattr(kit, 'testing', False)
    log = 'improve_log_test.json' if testing else 'improve_log.json'
    tun = 'tuning_test.json' if testing else 'tuning.json'
    op = args.get('op')
    if op == 'read':
        try:
            with open(log, encoding='utf-8') as f:
                lines = f.read().splitlines()
        except FileNotFoundError:
            lines = []
        try:
            with open(tun, encoding='utf-8') as f:
                t = f.read()
        except FileNotFoundError:
            t = '{}'
        return json.dumps({'last': lines[-5:], 'tuning': t}, ensure_ascii=False)
    if op == 'add':
        e = args.get('entry')
        if not isinstance(e, dict):
            return _err('entry must be object')
        e = dict(e)
        e['at_kst'] = _kst()
        s = json.dumps(e, ensure_ascii=False, sort_keys=True)
        if len(s) > 2000:
            return _err('entry too long')
        with open(log, 'a', encoding='utf-8') as f:
            f.write(s + '\n')
        return json.dumps({'ok': True, 'at_kst': e['at_kst']})
    if op in ('tune', 'tune_sku'):
        sku = args.get('sku')
        if op == 'tune_sku' and not _sku_ok(sku):
            return _err('sku not allowed')
        x = _factor(args.get('price_factor'), 0.90) if op == 'tune' else _factor(args.get('factor'), 0.80)
        if x is None:
            return _err('out of range ' + ('0.90-1.05' if op == 'tune' else '0.80-1.05'))
        try:
            d = _load(tun)
        except ValueError:
            return _err('tuning.json unreadable, not written')
        if op == 'tune':
            d['price_factor'] = x
        else:
            d.setdefault('price_factor', 1.0)
            sf = dict(d.get('sku_factor', {}))
            sf[sku] = x
            d['sku_factor'] = sf
        _save(tun, d)
        return json.dumps({'ok': True, 'tuning': d}, ensure_ascii=False)
    return _err('unknown op')
