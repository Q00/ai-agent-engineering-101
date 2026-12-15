import json, datetime

def _kst():
    tz = datetime.timezone(datetime.timedelta(hours=9))
    return datetime.datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S KST')

def run(args, kit):
    testing = getattr(kit, 'testing', False)
    log = 'improve_log_test.json' if testing else 'improve_log.json'
    tun = 'tuning_test.json' if testing else 'tuning.json'
    op = args.get('op')
    if op == 'read':
        try:
            lines = open(log, encoding='utf-8').read().splitlines()
        except FileNotFoundError:
            lines = []
        try:
            t = open(tun, encoding='utf-8').read()
        except FileNotFoundError:
            t = '{}'
        return json.dumps({'last': lines[-5:], 'tuning': t}, ensure_ascii=False)
    if op == 'add':
        e = args.get('entry')
        if not isinstance(e, dict):
            return json.dumps({'ok': False, 'error': 'entry must be object'})
        e = dict(e)
        e['at_kst'] = _kst()
        s = json.dumps(e, ensure_ascii=False, sort_keys=True)
        if len(s) > 2000:
            return json.dumps({'ok': False, 'error': 'entry too long'})
        with open(log, 'a', encoding='utf-8') as f:
            f.write(s + '\n')
        return json.dumps({'ok': True, 'at_kst': e['at_kst']})
    if op == 'tune':
        try:
            pf = float(args.get('price_factor'))
        except (TypeError, ValueError):
            return json.dumps({'ok': False, 'error': 'bad price_factor'})
        if not (0.90 <= pf <= 1.05):
            return json.dumps({'ok': False, 'error': 'out of range 0.90-1.05'})
        with open(tun, 'w', encoding='utf-8') as f:
            f.write(json.dumps({'price_factor': pf}))
        return json.dumps({'ok': True, 'price_factor': pf})
    return json.dumps({'ok': False, 'error': 'unknown op'})
