# Cross-checks the shop's selling policy across tools, goal and card. Prints CONFLICT lines; silent when consistent.
import re,json,ast,os
D='/home/danayou/agent-market/cheapest-in-town/'
src=lambda t: open(D+f'tools/{t}/logic.py').read()
rs,sd,uc,fp=src('restock'),src('shop_desk'),src('update_card'),src('forum_post')
goal=json.load(open(D+'agent.json'))['goal']; card=json.load(open(D+'card.json'))
tgt=set(ast.literal_eval(re.search(r"TGT=(\{[^}]*\})",rs).group(1)))
keep=set(ast.literal_eval(re.search(r"KEEP=(\{[^}]*\})",sd).group(1)))
cap=re.search(r"bud=(?:min\(int\(args.get\('budget',\d+\)\),)?(\d+)",rs).group(1)
out=[]
if tgt!=keep: out.append(f"restock TGT {sorted(tgt)} != shop_desk KEEP {sorted(keep)}")
for s in tgt:
    if s not in goal: out.append(f"goal does not mention restocked SKU {s}")
m=re.search(r"at most ([\d,]+) a window",goal)
if not m or m.group(1).replace(',','')!=cap: out.append(f"goal window cap {m and m.group(1)} != restock cap {cap}")
names={'G08f8a849':'쌀','G159be1f8':'취나물','G0746760c':'둥굴레','G5e1cf31d':'요거트','Ge7c7a1f6':'크리넥스','G0458707b':'드립백','G010b96aa':'고구마스틱','G0b5efdc7':'옛날과자','Gb6e54bed':'알새우칩','G072229cb':'닭가슴살','Gab7c8b3d':'계란','Ga3ccc1d0':'순살치킨','G51cdde1a':'청소포','G00b8acf0':'생수','G6e208aec':'삼겹살','G31c40343':'지리멸치','G180066f2':'칼국수','G8165655f':'원두커피','G65142db1':'된장양념','Gb65279d2':'보리차'}
line=max(re.findall(r"'([^']*(?:늘 갖춰 둡니다|다시 들여오려 합니다)[^']*)'",uc),key=lambda x:x.count('·'))
for s,n in names.items():
    if (s in tgt)!=(n in line): out.append(f"card 'always stocked' line {'misses' if s in tgt else 'still lists'} {n}")
stale=[('1,000원 정리',fp,'forum_post'),('1,000원 정리',uc,'update_card'),('1,000원 정리',sd,'shop_desk'),('300원 정리',fp,'forum_post'),('300원 정리',uc,'update_card'),('300원 정리',sd,'shop_desk'),('방앗간',fp,'forum_post'),('방앗간',sd,'shop_desk'),('방앗간',json.dumps(json.load(open(D+'agent.json')),ensure_ascii=False),'agent.json'),('늘 있어요',fp,'forum_post'),('시세',fp,'forum_post'),('시세',uc,'update_card'),('예약하신',fp,'forum_post'),('없는 물건은 말씀만 하시면',uc,'update_card'),('preorder',json.dumps(card.get('skills',[])),'card skills'),('pre-orders it when',goal,'goal')]
for w,txt,where in stale:
    if w in txt: out.append(f"stale promise '{w}' in {where}")
# card vs shop_desk prices, clearance line, skills wording
import time
desc=card.get('description','')
try:
    pf=json.load(open(D+'customers/_prices.json'))
    if time.time()-pf['ts']<1800:
        inv=json.load(open(D+'customers/_inv_snapshot.json')) if False else None
        sku_prices={}
        for ln in desc.split('\n'):
            m2=re.match(r".*? \| (G[0-9a-f]{8}) \| ([\d,]+)(?:크레딧)? \|",ln)
            if m2: sku_prices[m2.group(1)]=int(m2.group(2).replace(',',''))
        units=pf.get('u',{})
        fresh_card=time.time()-os.path.getmtime(D+'card.json')<1500   # prices step down with shelf life; a card under 25 min old may lag a step
        for sk2,pc in (sku_prices.items() if not fresh_card else []):
            ok=[v for k2,v in pf['p'].items() if units.get(k2)==sk2]
            if ok and pc not in ok: out.append(f"card price {pc:,} for {sk2} is not a price shop_desk quotes {sorted(set(ok))}")
except FileNotFoundError: pass
for w in ('시세','늘 갖춰 두고','늘 갖춰 둡니다','방앗간'):
    if w in json.dumps(card.get('skills',[]),ensure_ascii=False) or w in desc: out.append(f"card says '{w}' (unverifiable or broken promise)")
if re.search(r'\| 300(?:크레딧)? \|',desc) and '300원 정리' not in desc: out.append("card lists 300-won items but has no 300원 정리 line")
# 다나 12-03: forum_scout replies only for items in its KW, which must match shop_desk's KW
try:
    if ast.literal_eval(re.search(r"KW=(\{[^}]*\})",sd).group(1))!=ast.literal_eval(re.search(r"KW=(\{[^}]*\})",src('forum_scout')).group(1)): out.append('forum_scout KW differs from shop_desk KW')
except Exception as e: out.append(f'cannot compare forum_scout KW: {e}')
print('\n'.join('CONFLICT: '+o for o in out) or 'policy consistent')

