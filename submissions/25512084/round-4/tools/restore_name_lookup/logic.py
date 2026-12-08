from pathlib import Path
import os
HELPER=r'''
# NAME_LOOKUP_V1
_LABELS={'새청무':'새청무','독도사랑':'독도사랑','한계란':'한계란','한끼해줘':'한끼해줘','크리넥스':'크리넥스','맥심':'맥심','둥굴레':'둥굴레','몽베스트':'몽베스트','한상궁':'한상궁','신라명과':'신라명과'}
_SIZES=re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|g|ml|l|구|롤|병|미|t|봉)(?![a-z])',re.I)
def _sizes(s):
    d={}
    for num,unit in _SIZES.findall(s.lower()):
        u=unit.lower();v=float(num)
        if u=='kg':u='g';v*=1000
        if u=='l':u='ml';v*=1000
        d.setdefault(u,set()).add(round(v,5))
    return d

def _named_unit(q,inv,cn,now,grade,budget,core):
    query=q.lower(); keys=_kw(query); sizes=_sizes(query)
    labels=[v for k,v in _LABELS.items() if k in query]
    if not keys and not labels:return None
    hit={}
    for u in inv:
        if not isinstance(u,dict):continue
        sku=str(u.get('sku') or '').lower()
        if not sku or sku in hit:continue
        name=str(u.get('name') or cn.get(sku,{}).get('name') or '').lower()
        if keys and not (keys&_kw(name)):continue
        if labels and not all(x in name for x in labels):continue
        ns=_sizes(name)
        if any(not (values&ns.get(k,set())) for k,values in sizes.items()):continue
        hit[sku]=name
    if len(hit)!=1:return None
    return core.find_unit(inv,cn,next(iter(hit)),grade,now,budget)
'''

def patch(s):
    if '# NAME_LOOKUP_V1' in s:return s
    changes=[('res,why=core.pick6(q,inv,cn,now,grade,budget)\n        if res:got=res','got=_named_unit(q,inv,cn,now,grade,budget,core)'),("|아직\\s*(?:구매|결제)\\s*(?:안|못)","|아직\\s*(?:구매|결제)\\s*(?:안|못)|(?:안|못)\\s*(?:살|사|구매|주문|결제)|(?:사지|살지|주문하지)\\s*않") , ('발급\\s*해\\s*주|주세요','발급\\s*해\\s*주|발급(?:해)?\\s*부탁|발급해\\s*주세요|주세요')]
    for a,b in changes:
        if s.count(a)!=1:raise ValueError('marker not unique: '+a)
        s=s.replace(a,b,1)
    return s+'\n'+HELPER

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):return {'ok':False,'error':'mode'}
    p=Path('data/merchant_switch.py');s=p.read_text();out=patch(s);compile(out,str(p),'exec')
    if out!=s and mode=='apply':
        p.with_suffix('.pre_name_v1.bak').write_text(s)
        tmp=p.with_suffix('.name_v1.tmp');tmp.write_text(out);os.replace(tmp,p)
    return {'ok':True,'changed':out!=s,'applied':out!=s and mode=='apply'}
