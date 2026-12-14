import json, re, httpx
exec(compile(open('tools/deskops/logic.py', encoding='utf-8').read(), 'deskops', 'exec'), globals())
_original_pick_reply = pick_reply
_original_publish_shelf = publish_shelf
_original_run = run
_trial_lines = []
_trial_posts = []

def _apple(q, lines, posts):
    p = next((p for p in posts if p.get('id') == q.get('thread') and p.get('role') == 'buyer'), None)
    if not p: return None
    text = str(p.get('text') or '')
    if '사과' not in text or not re.search(r'못\s*구|품절|없어|찾', text): return None
    sizes = re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|킬로그램|그램|개입)', text, re.I)
    times = re.findall(r'(\d+)\s*(시간|일)\s*이상', text)
    if not sizes or not times: return None
    norm = lambda s: re.sub(r'\s+', '', str(s)).lower()
    for ln in lines:
        name = str(ln.get('name') or '')
        grade = ln.get('grade')
        if '사과' not in name or grade not in ('A','B') or any(norm(s) not in norm(name) for s in sizes): continue
        wanted = re.findall(r'([ABC])\s*등급', text, re.I)
        if wanted and any(g.upper()!=grade for g in wanted): continue
        for u in ln.get('units') or []:
            h, price = u.get('hours'), u.get('price')
            if u.get('hold') or u.get('clear') or not isinstance(h,(int,float)) or h <= 0 or not isinstance(price,int) or price <= 0: continue
            if any(h < int(n)*(24 if k=='일' else 1) for n,k in times): continue
            return {'thread':q['thread'], 'text':f'찾으시는 사과를 못 구하셔서 아쉬우셨겠습니다. {name} · {grade}등급 · 남은 {h}시간 · {price:,}크레딧입니다. 재고는 변동될 수 있습니다.'}
    return None

def pick_reply(rows, done):
    for q in rows:
        if not _original_pick_reply([q], done): continue
        result = _apple(q, _trial_lines, _trial_posts)
        if result: return result
    return _original_pick_reply(rows, done)

def publish_shelf(args, kit, lines, now):
    global _trial_lines, _trial_posts
    _trial_lines, _trial_posts = [], []
    try:
        r = httpx.get(kit.market.rstrip('/')+'/api/forum', params={'limit':100,'role':'buyer'}, timeout=5)
        r.raise_for_status()
        posts = r.json()
        if isinstance(posts,list): _trial_posts, _trial_lines = posts, lines
    except Exception: pass
    try: return _original_publish_shelf(args, kit, lines, now)
    finally: _trial_lines, _trial_posts = [], []

def run(args, kit):
    return _original_run(args, kit)
