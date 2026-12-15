import json, re, time

KNOWN = ['호칭', '구매·흥정 이력', '선호 품목', '가격 민감도', '개인 맥락', '불만·환불', '고정 정보']
FIXED = ['사는 동네', '최근 산 품목', '오늘 정보', '확인 시각']

def identity(value):
    s = str(value or '')
    low = s.lower()
    if 'a person in your app' in low or 'did not say who it is' in low:
        return None
    m = re.search(r"says it is\s+(['\"])(.*?)\1", s, re.I)
    if m:
        s = m.group(2)
    s = s.strip().strip(" \t\r\n'\"[]")[:40]
    return s or None

def empty(v):
    return v is None or v is False or v == '' or v == []

def clean_speech(value):
    vals = value if isinstance(value, list) else [value]
    out = []
    for v in vals:
        if v is None or str(v).strip() == '':
            continue
        s = re.sub(r'^손님 말:\s*', '', str(v).strip())
        out.append('손님 말:' + s[:10])
    return out

def run(args, kit):
    who = identity(args.get('customer'))
    if who is None:
        return {'anonymous': True}
    op = args.get('op')
    if op not in ('get', 'update'):
        return {'error': 'op must be get or update'}
    path = 'customers.test.json' if getattr(kit, 'testing', False) else 'customers.json'
    try:
        with open(path, 'r', encoding='utf-8') as f:
            db = json.load(f)
        if not isinstance(db, dict): db = {}
    except (FileNotFoundError, ValueError, OSError):
        db = {}
    key = who.strip().strip("'\"[]")[:40]
    now = int(time.time())
    rec = db.get(key)
    is_new = rec is None
    if is_new:
        rec = {'호칭':'', '구매·흥정 이력':[], '선호 품목':[], '가격 민감도':'mid', '개인 맥락':[], '불만·환불':[], '방문 횟수':0, '마지막 방문 시각':0, '고정 정보':{'사는 동네':'', '최근 산 품목':[], '오늘 정보':{}, '확인 시각':0}}
        db[key] = rec
    if op == 'get':
        if is_new or now - int(rec.get('마지막 방문 시각') or 0) > 1800:
            rec['방문 횟수'] = int(rec.get('방문 횟수', 0)) + 1
            rec['마지막 방문 시각'] = now
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(db, f, ensure_ascii=False, separators=(',', ':'))
        if is_new:
            return {'new': True}
        fixed = rec.get('고정 정보') if isinstance(rec.get('고정 정보'), dict) else {}
        return {'new':False, '호칭':rec.get('호칭',''), '방문 횟수':rec.get('방문 횟수',0), '마지막 방문':rec.get('마지막 방문 시각',0), '최근 구매':(rec.get('구매·흥정 이력') or [])[-2:], '선호 품목':(rec.get('선호 품목') or [])[-3:], '가격 민감도':rec.get('가격 민감도','mid'), '개인 맥락 키워드':(rec.get('개인 맥락') or [])[-2:], '고정 정보':{'사는 동네':fixed.get('사는 동네',''), '최근 산 품목':(fixed.get('최근 산 품목') or [])[-3:], '오늘 정보':fixed.get('오늘 정보',{}), '확인 시각':fixed.get('확인 시각',0)}}
    fields = args.get('fields') or {}
    if not isinstance(fields, dict):
        return {'error':'fields must be an object', 'known_fields':KNOWN}
    unknown = [k for k in fields if k not in KNOWN]
    if unknown:
        return {'error':'unknown field', 'unknown':unknown, 'known_fields':KNOWN}
    for field, value in fields.items():
        if field == '고정 정보':
            if not isinstance(value, dict): continue
            old = rec.get('고정 정보') if isinstance(rec.get('고정 정보'), dict) else {}
            rec['고정 정보'] = {k:(old.get(k) if empty(value.get(k, [] if k == '최근 산 품목' else '')) and k in old else value.get(k, [] if k == '최근 산 품목' else '')) for k in FIXED}
        elif field in ('개인 맥락','불만·환불'):
            old = rec.get(field) if isinstance(rec.get(field),list) else []
            rec[field] = (old + clean_speech(value))[-5:]
        elif field == '선호 품목':
            old = rec.get(field) if isinstance(rec.get(field),list) else []
            vals = value if isinstance(value,list) else [value]
            rec[field] = (old + [str(x) for x in vals if x is not None and str(x).strip()])[-20:]
        elif field == '구매·흥정 이력':
            old = rec.get(field) if isinstance(rec.get(field),list) else []
            vals = value if isinstance(value,list) else [value]
            rec[field] = (old + vals)[-20:]
        elif field == '가격 민감도':
            if value in ('low','mid','high'): rec[field] = value
        else:
            rec[field] = value
    if is_new:
        rec['방문 횟수'] = 1
        rec['마지막 방문 시각'] = now
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False, separators=(',', ':'))
    return {'ok':True, 'customer':key, '방문 횟수':rec.get('방문 횟수',0), 'updated':list(fields.keys())}
