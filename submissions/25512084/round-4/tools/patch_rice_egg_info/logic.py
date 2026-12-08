from pathlib import Path
import os

PATCH=r'''

# RICE_EGG_INFO_V1
_REI_PREVIOUS=answer
_REI_RICE=re.compile(r'(?:새청무\s*(?:쌀)?|쌀)\s*5\s*(?:kg|㎏|킬로)(?![a-z0-9])',re.I)
_REI_EGG=re.compile(r'(?:계란|달걀|유정란)\s*(?:10\s*[~～–-]\s*)?20\s*(?:구|알)(?!\s*이[하상내])')
_REI_GRADE=re.compile(r'([ABC])\s*등급',re.I)
_REI_UNSUPPORTED=re.compile(r'제외|말고|아닌|빼고|이하|이상|이내|최대|최소|예산|합계|합쳐|합산|미만|초과|보다|환불|취소|서명|결제서|살게|사겠습니다|구매하겠|결제하겠|주문해|주세요.{0,5}구매')

class _REI_ReadKit:
    def __init__(self,kit): self._kit=kit
    def __getattr__(self,key):
        if key in ('sign','sign_jwt','pay'): raise RuntimeError('information only')
        return getattr(self._kit,key)

def _rei_intent(text):
    if len(text)>420 or _REI_UNSUPPORTED.search(text) or not re.search(r'재고|가격|상품명|소비기한|남은 기한|유통기한',text): return None
    r=_REI_RICE.search(text); e=_REI_EGG.search(text)
    if not r or not e or r.end()>e.start() or not re.fullmatch(r'\s*(?:이랑|하고|과|와|,|및|그리고)\s*',text[r.end():e.start()]): return None
    if re.search(r'\d+\s*(?:팩|포|상자|박스|세트)',text): return None
    tail=text[e.end():]
    grades={x.upper() for x in _REI_GRADE.findall(tail)}
    if len(grades)>1 or (grades and not re.search(r'새청무.{0,35}[ABC]\s*등급',tail,re.I)): return None
    if len(re.findall(r'\d[\d,]*\s*(?:원|크레딧)',text))>1: return None
    if re.search(r'\d\s*(?:원|크레딧)',text) and not re.search(r'쌀은.{0,80}새청무.{0,60}\d\s*(?:원|크레딧)',tail): return None
    if re.search(r'당일|신선한|넉넉|오래|무항생제가 아닌|난각번호\s*[2-4]|\d\s*(?:시간|일)\s*(?:남|남은)',text): return None
    return next(iter(grades),'')

def _rei_line(kit, sku, name, grade):
    try:
        q=name+' '+sku+(' '+grade+'등급' if grade else '')+' 가격과 소비기한만 알려주세요. 결제서는 필요 없습니다.'
        res=_REI_PREVIOUS({'text':q},_REI_ReadKit(kit))
        if res.get('state')!='input_required' or res.get('data'): return None
        for line in str(res.get('reply','')).splitlines():
            line=line.removeprefix('알겠습니다. 결제서는 발급하지 않았습니다. ')
            m=re.fullmatch(r'([^|]+\|\s*SKU\s+'+re.escape(sku)+r'\s*\|\s*가격\s+[\d,]+크레딧\s*\|\s*등급\s+([ABC])\s*\|\s*소비기한\s+[^|]+)',line.split(' 결제를 원하시면')[0].split(' 결제를 원하실 때')[0],re.I)
            if m and (not grade or m[2].upper()==grade): return m[1]
    except Exception: pass
    return None

def answer(args,kit):
    g=_rei_intent(str(args.get('text') or ''))
    if g is None: return _REI_PREVIOUS(args,kit)
    rice=_rei_line(kit,'G08f8a849','독도사랑 새청무 쌀 5kg',g)
    eggs=[_rei_line(kit,'Gab7c8b3d','한계란 유정란 20구',x) for x in ('B','C')]
    lines=[rice or '새청무 쌀 5kg '+(g+'등급: ' if g else ': ')+'요청하신 조건의 재고를 확인하지 못했습니다.']
    lines.extend([x for x in eggs if x] or ['10~20구 계란: 현재 판매 조건을 확인하지 못했습니다.'])
    return {'reply':'현재 확인한 상품별 조건입니다. 결제서는 발급하지 않았습니다.\n'+'\n'.join(lines)+'\n구매를 결정하시면 상품명과 등급을 말씀해 주세요.', 'state':'input_required'}
'''

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('apply','dry_run'):return {'ok':False,'error':'invalid mode'}
    p=Path('data/merchant_core.py'); src=p.read_text()
    if '# RICE_EGG_INFO_V1' in src:return {'ok':True,'already':True}
    dst=src.rstrip()+PATCH+'\n'
    compile(dst,str(p),'exec')
    if mode=='apply' and not kit.testing:
        Path('data/merchant_core.pre_rice_egg.py').write_text(src)
        t=Path('data/merchant_core.rice_egg.tmp'); t.write_text(dst); os.replace(t,p)
    return {'ok':True,'applied':mode=='apply' and not kit.testing,'compiled':True}
