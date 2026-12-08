import json, os, re, statistics, time
import httpx

STOP = set('이랑 이고 은 는 이 가 을 를 도 와 과 에서 하고 한참 오래 너무 좀 더 다 및 것 때 데 게 걸어 걸어서 바람 세도 세지만 만해 만해요 필요 해요 했고 됐네 됐고 떨어질 넘었 시장 사야 살 사러 장 볼 거예요 예요 네요 심더'.split())

def _load(p, d):
    try:
        with open(p, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d

def _rows(hist):
    if isinstance(hist, dict):
        r = hist.get('settlements')
        if isinstance(r, list):
            return r
    return hist if isinstance(hist, list) else []

def _events(hist):
    out = []
    for r in _rows(hist):
        if not isinstance(r, dict):
            continue
        s = str(r.get('sku') or '').strip()
        b = str(r.get('buyer_id') or r.get('buyer') or '').strip()
        t = r.get('timestamp', r.get('ts'))
        try:
            t = float(t)
        except Exception:
            continue
        if not s or not b:
            continue
        raw = (b + ' ' + s + ' ' + str(r.get('product_name') or '')).lower()
        if 'synthetic' in raw or 'testbuyer' in raw or 'buyer b' in raw:
            continue
        grade = r.get('grade')
        amt = r.get('amount', r.get('price'))
        try:
            amt = float(amt)
        except Exception:
            amt = None
        out.append({'t': t, 'buyer': b, 'sku': s, 'grade': grade, 'amount': amt})
    out.sort(key=lambda x: x['t'])
    return out

def _median_interval(ts):
    if len(ts) < 2:
        return None
    gaps = [(ts[i] - ts[i-1]) / 3600.0 for i in range(1, len(ts))]
    gaps = [g for g in gaps if g > 0]
    return statistics.median(gaps) if gaps else None

def _holdout(ev, holdout):
    by = {}
    for e in ev:
        by.setdefault((e['buyer'], e['sku']), []).append(e['t'])
    sku_ts = {}
    for e in ev:
        sku_ts.setdefault(e['sku'], []).append(e['t'])
    ind_err, sku_err, pop_err = [], [], []
    hits = {'ind': 0, 'sku': 0, 'pop': 0}
    n = 0
    for (b, s), ts in by.items():
        if len(ts) < 3:
            continue
        train, test = ts[:-holdout], ts[-holdout:]
        if not train or not test:
            continue
        med = _median_interval(train)
        allmed = _median_interval([x for x in sku_ts.get(s, []) if x <= train[-1]])
        # popularity baseline: median global interval across all skus
        pop_meds = [v for v in (_median_interval([x for x in sku_ts.get(k, [])]) for k in sku_ts) if v]
        popmed = statistics.median(pop_meds) if pop_meds else None
        for actual in test:
            n += 1
            base = train[-1]
            preds = {}
            if med: preds['ind'] = base + med*3600
            if allmed: preds['sku'] = base + allmed*3600
            if popmed: preds['pop'] = base + popmed*3600
            for k, p in preds.items():
                err = abs(p - actual) / 3600.0
                {'ind': ind_err, 'sku': sku_err, 'pop': pop_err}[k].append(err)
                if err <= max(1.0, (med or 24) * 0.25):
                    hits[k] += 1
            train = train + [actual]
    def summ(errs, h):
        return {'n': len(errs), 'mae_hours': round(statistics.mean(errs), 2) if errs else None, 'hit_rate': round(h/len(errs), 3) if errs else None}
    return {'predictions': n, 'individual_median_model': summ(ind_err, hits['ind']), 'sku_median_baseline': summ(sku_err, hits['sku']), 'popularity_baseline': summ(pop_err, hits['pop'])}

def _village(kit):
    sig = {}
    try:
        r = httpx.get(kit.market + '/api/village', timeout=12, headers={'authorization': 'Bearer ' + kit.token('shop')})
        if r.status_code >= 300:
            return sig, r.status_code
        v = r.json()
    except Exception as ex:
        return {'_error': str(ex)}, 0
    texts = []
    for p in v.get('in_town', []) or []:
        if isinstance(p, dict) and p.get('thinking'):
            texts.append(str(p['thinking']))
    counts = {}
    for tx in texts:
        for w in re.findall(r'[가-힣]{2,}', tx):
            if w in STOP:
                continue
            counts[w] = counts.get(w, 0) + 1
    top = sorted(counts.items(), key=lambda x: -x[1])[:40]
    return {'in_town_count': len(texts), 'keyword_counts': dict(top), 'wanting_to_come': v.get('wanting_to_come')}, 200

KEN = {'쌀': ['쌀','백미','현미'], '계란': ['계란','달걀'], '두부': ['두부'], '생수': ['생수','물'], '김치': ['김치'], '빵': ['빵','단팥빵','디저트'], '커피차': ['커피','차'], '세제': ['세탁세제','주방세제','세제'], '치약': ['치약','칫솔'], '나물채소': ['나물','채소','야채','취나물','시금치','콩나물','쌈채소'], '생선': ['생선','고등어','가자미','반찬'], '고기': ['고기','삼겹살']}

def run(args, kit):
    horizon = float(args.get('horizon_hours', 72))
    holdout = max(1, int(args.get('holdout', 1)))
    path = args.get('history_path') or 'data/customer_history.json'
    hist = _load(path, {})
    ev = _events(hist)
    now = time.time()
    by = {}
    for e in ev:
        by.setdefault((e['buyer'], e['sku']), []).append(e)
    forecasts = []
    for (b, s), arr in by.items():
        arr.sort(key=lambda x: x['t'])
        ts = [x['t'] for x in arr]
        med = _median_interval(ts)
        elapsed = (now - ts[-1]) / 3600.0
        due = bool(med is not None and elapsed >= max(0.0, med*0.75))
        grades = [x['grade'] for x in arr if x['grade']]
        prices = [x['amount'] for x in arr if x['amount'] is not None]
        forecasts.append({'buyer': b, 'sku': s, 'purchases': len(arr), 'median_interpurchase_hours': round(med,2) if med else None, 'hours_since_last': round(elapsed,2), 'expected_next_window_hours': ([round(max(0,med-elapsed),2), round(max(0,med*1.25-elapsed),2)] if med else None), 'due': due, 'preferred_grades': list(dict.fromkeys(grades)), 'median_price': round(statistics.median(prices),1) if prices else None, 'confidence': round(min(1.0, 0.25*len(arr)+0.15*min(3, len([g for g in ([(ts[i]-ts[i-1]) for i in range(1,len(ts))]) if g>0]))), 3)})
    forecasts.sort(key=lambda x: (not x['due'], -(x['confidence'])))
    village, status = _village(kit)
    kc = village.get('keyword_counts', {}) if isinstance(village, dict) else {}
    products = {}
    for e in ev:
        p = products.setdefault(e['sku'], {'ts': [], 'name': str(e.get('product_name') or '')})
        p['ts'].append(e['t'])
    ranking = []
    for s, p in products.items():
        ts = p['ts']
        recent = sum(1 for t in ts if now-t <= horizon*3600)
        vsig = 0
        for cat, kws in KEN.items():
            if any(k in p['name'] or k in s for k in kws):
                vsig = max(vsig, sum(kc.get(w, 0) for w in kws) + getattr(cat, 'x', 0))
        for w in re.findall(r'[가-힣]{2,}', p['name']):
            vsig += kc.get(w, 0)
        ranking.append({'sku': s, 'product_name': p['name'][:40], 'recent_purchases': recent, 'historical_purchases': len(ts), 'village_signal': vsig, 'expected_near_term_score': round(recent + 0.25*len(ts) + 2.0*vsig, 2)})
    ranking.sort(key=lambda x: -x['expected_near_term_score'])
    out = {'generated_at': now, 'records_used': len(ev), 'buyer_sku_forecasts': forecasts[:200], 'product_ranking': ranking[:50], 'village': village, 'village_status': status, 'validation': _holdout(ev, holdout)}
    try:
        os.makedirs('data', exist_ok=True)
        with open('data/demand_forecast.json', 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False)
    except Exception:
        pass
    return out
