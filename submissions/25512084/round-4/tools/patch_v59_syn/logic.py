import re, shutil, os

SCORE_NEW = '''SYN_GROUPS=(
 ('크리넥스','휴지','티슈','화장지','키친타월'),
 ('계란','달걀','특란','등급란','유정란','난각'),
 ('쌀','백미','현미','햅쌀','새청무'),
 ('김치','총각김치','알타리','깍두기'),
 ('생수','몽베스트','먹는물'),
 ('커피','커피믹스','맥심'),
 ('차','둥굴레','둥글레','녹차','홍차'),
)


def _syn_set(text):
 t=str(text or '')
 out=set()
 for g in SYN_GROUPS:
  if any(w in t for w in g):
   out.add(g[0])
 return out


def _score(q,name,sku):
 q=str(q or '');sc=0
 if sku and sku.lower() in q.lower():sc+=100
 nm=str(name or '')
 for tok in NAMES:
  if tok in q and tok in nm:sc+=20
 qs=_syn_set(q);ns=_syn_set(nm)
 if qs and ns and (qs & ns): sc+=25
 for w in re.findall(r'[가-힣]{2,}',q):
  if w in nm:sc+=5
 return sc
'''

LIVE_NEW = '''NO_EXPIRY=10**12


def _live(inv,now):
 out=[]
 for u in inv or []:
  if not isinstance(u,dict):continue
  raw=u.get('expires_at')
  if raw is None or raw=='':
   out.append((u,float(NO_EXPIRY)));continue
  try:e=float(raw)
  except (TypeError,ValueError):continue
  if e>now:out.append((u,e))
 return out
'''


def run(args, kit):
    p = args.get('path') or 'data/merchant_v59.py'
    mode = args.get('mode') or 'dry_run'
    src = open(p, encoding='utf-8').read()
    changed = []
    if 'SYN_GROUPS=' not in src:
        m = re.search(r"def _score\(q,name,sku\):\n(?:[ \t]+.*\n)+", src)
        if not m:
            return {'ok': False, 'error': 'score_not_found'}
        src = src[:m.start()] + SCORE_NEW + src[m.end():]
        changed.append('score')
    if 'NO_EXPIRY' not in src:
        m = re.search(r"def _live\(inv,now\):\n(?:[ \t]+.*\n)+", src)
        if not m:
            return {'ok': False, 'error': 'live_not_found', 'changed': changed}
        src = src[:m.start()] + LIVE_NEW + src[m.end():]
        changed.append('live')
    if not changed:
        return {'ok': True, 'changed': False, 'note': 'already_patched'}
    try:
        compile(src, p, 'exec')
    except SyntaxError as e:
        return {'ok': False, 'compile_error': str(e)}
    if mode != 'apply':
        return {'ok': True, 'dry_run': True, 'changed': changed}
    bak = p + '.bak_syn'
    shutil.copyfile(p, bak)
    tmp = p + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(src)
    os.replace(tmp, p)
    return {'ok': True, 'applied': True, 'changed': changed, 'backup': bak}
