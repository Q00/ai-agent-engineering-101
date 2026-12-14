import json, re, time, httpx
exec(compile(open('tools/deskops/logic.py', encoding='utf-8').read(), 'deskops', 'exec'), globals())
_original_pick_reply = pick_reply
_original_run = run

def _eligible(q, lines):
    post = str(q.get('public_text') or q.get('source_text') or '')
    answer = str(q.get('text') or '')[:240]
    if not (q.get('public') is True and '취나물' in post and re.search(r'반찬|무침', post) and re.search(r'바로\s*먹|조리\s*없이|즉석', post) and re.search(r'못\s*구|없어|품절|찾', post)): return False
    sizes = re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|킬로그램|그램)', post, re.I)
    grades = re.findall(r'([ABC])\s*등급', post, re.I)
    hours = re.findall(r'(\d+)\s*(시간|일)\s*이상', post)
    for ln in lines:
        name = str(ln.get('name') or '')
        if '취나물' not in name or not re.search(r'반찬|무침', name) or ln.get('grade') not in ('A','B'): continue
        if any(re.sub(r'\s+','',x).lower() not in re.sub(r'\s+','',name).lower() for x in sizes): continue
        if grades and any(g.upper() != ln['grade'] for g in grades): continue
        if name not in answer or ln['grade']+'등급' not in answer: continue
        for u in ln.get('units') or []:
            h = u.get('hours')
            if u.get('hold') or not u.get('unit') or h is None or h <= 0: continue
            if any(h < int(n)*(24 if kind=='일' else 1) for n,kind in hours): continue
            if not re.search(r'남은\s*'+str(int(h))+r'\s*(?:h|시간)', answer, re.I): continue
            return True
    return False

def pick_reply(rows, done):
    # Live shelf is supplied only by a trusted caller at posting time. No evidence means no priority.
    lines = globals().get('_candidate_live_lines', [])
    for q in rows:
        if _eligible(q, lines):
            found = _original_pick_reply([q], done)
            if found: return found
    return _original_pick_reply(rows, done)

def run(args, kit):
    # Trial harness can inspect selection; untrusted supplied inventory is never accepted.
    return _original_run(args, kit)
