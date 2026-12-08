import os, re, shutil, time

P='data/merchant_switch.py'
KW = '넉넉|넥넥|넛넛|너너|더\\s*긴|길게|오래|여유|기한'

BLOCK = (
"    # LQ7: longq 요청 → 같은 SKU 내 잔여기한 최장 유닛 우선 선택\n"
"    _lq7=bool(re.search(r'" + KW + "',q))\n"
"    if _lq7:\n"
"        _s7=sk.group(0).lower() if sk else ''\n"
"        if not _s7 and got:_s7=str(got[1].get('sku','')).lower()\n"
"        if not _s7 and mem:_s7=str(mem.get('sku') or '').lower()\n"
"        _g7=grade\n"
"        try:\n"
"            _pg7=core._pick_grade(q)\n"
"        except Exception:\n"
"            _pg7=None\n"
"        if _pg7 is not None:_g7=_pg7\n"
"        elif not gm:_g7=None\n"
"        if _s7:\n"
"            try:\n"
"                _u7=core.find_unit(inv,cn,_s7,_g7,now,budget,longest=True)\n"
"            except Exception:\n"
"                _u7=None\n"
"            if _u7:got=_u7\n"
)

ANCHOR='    if not got:\n        brief=core.stock_brief(inv,cn,now)'
GOTINIT='    got=None\n'
MP_LINE="    if stale(q,mem,cn,inv):mem=None\n"

def _base():
    d=os.path.dirname(os.path.abspath(__file__))
    for _ in range(7):
        p=os.path.join(d,P)
        if os.path.exists(p): return p
        d=os.path.dirname(d)
    return P

def run(args,kit):
    p=args.get('path') or _base()
    if not os.path.exists(p):
        return {'ok':False,'error':'missing','path':p}
    src=open(p,encoding='utf-8',errors='replace').read()
    if args.get('mode')=='selftest':
        rx=re.compile(KW)
        toks=['더 넉넉한 재고 있나요','기한이 내일 새벽까지면 부담','오래 가는 걸로','단순 구매 문의','참치 주세요']
        return {'ok':True,'mode':'selftest','hits':[t for t in toks if rx.search(t)],'anchor':ANCHOR in src}
    lines=src.split(chr(10))
    keep=[]
    pruned=0
    skip=False
    for ln in lines:
        if '# LQ5' in ln or '# LQ6' in ln:
            skip=True; pruned+=1; continue
        if skip:
            if ln.startswith('    if not got:'):
                skip=False
                keep.append(ln)
            continue
        keep.append(ln)
    src2=chr(10).join(keep)
    got_init=bool(re.search(r'^    got=None$',src2,re.M))
    if not got_init:
        if MP_LINE in src2:
            src2=src2.replace(MP_LINE, MP_LINE+GOTINIT, 1)
        else:
            return {'ok':False,'error':'mem anchor missing','pruned':pruned}
        got_init='added'
    if '# LQ7' in src2:
        pass
    else:
        if ANCHOR not in src2:
            return {'ok':False,'error':'anchor missing','pruned':pruned,'got_init':got_init}
        src2=src2.replace(ANCHOR, BLOCK+ANCHOR, 1)
    try:
        compile(src2,p,'exec')
    except SyntaxError as e:
        return {'ok':False,'error':'compile','detail':str(e),'pruned':pruned,'got_init':got_init}
    if args.get('mode')=='dry_run':
        return {'ok':True,'applied':0,'dry_run':True,'pruned':pruned,'got_init':got_init}
    bak=p+'.bak_lq7_%d'%int(time.time())
    shutil.copyfile(p,bak)
    with open(p,'w',encoding='utf-8') as f:
        f.write(src2)
    try:
        compile(open(p,encoding='utf-8').read(),p,'exec'); err=None
    except SyntaxError as e:
        err=str(e)
    return {'ok':err is None,'applied':1,'pruned':pruned,'got_init':got_init,'backup':bak,'compile_error':err}
