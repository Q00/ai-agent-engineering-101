import json,math,re
from pathlib import Path
EGG='Gab7c8b3d'
PACK=re.compile(r'\d+(?:\.\d+)?\s*(?:kg|ml|g|L|팩|개입|개|봉|구|알|병|포|롤|인분|세트|마리)(?![a-z])',re.I)
FORMS={
 r'자반\s*고등어':'자반고등어',r'광어.*지느러미\s*회':'광어 지느러미회',
 r'프링글스':'프링글스',r'새우\s*볶음밥':'새우볶음밥',r'김치\s*볶음밥':'김치볶음밥',
 r'볶음밥':'볶음밥',r'손질.*가자미':'손질 가자미',r'총각\s*김치':'총각김치',
 r'실큰\s*두부':'실큰두부',r'계란|달걀|유정란|대란|특란|난각번호':'계란',r'칼국수':'칼국수',
}
BRAND=re.compile(r'^(?:(?:Fresh|풀무원|오뚜기|비비고|CJ|농심|노브랜드|롯데|고메|동원|사조)\s*)+',re.I)
FILLER=re.compile(r'(^|\s)(?:대|중|소|내외|이내|전후|용량)(?=\s|$)')

def product(row):
    raw=' '.join(str(row.get('name') or '').split())
    if not raw:return str(row.get('category') or row.get('sku','')).split('>')[-1][:20]
    visible=re.sub(r'\([^()]*\)|\[[^\[\]]*\]|【[^】]*】',' ',raw)
    visible=BRAND.sub('',visible.strip())
    packs=PACK.findall(visible) or PACK.findall(raw)
    portion=packs[-1].replace(' ','') if packs else ''
    text=re.sub(r'[/|·_-]+',' ',PACK.sub(' ',visible))
    core=' '.join(FILLER.sub(' ',text).split())
    item=next((label for pattern,label in FORMS.items() if re.search(pattern,raw)),None)
    if not item:
        if not re.search(r'[가-힣a-zA-Z]{2,}',core):
            return raw[:20]
        item=' '.join(core.split()[-4:])[:20]
    return (item+' '+portion).strip()

def life(seconds):
    seconds=max(0,int(seconds))
    return f'{seconds//3600}시간 {seconds%3600//60}분'


def post_line(u,prices,now,clearance):
    sku,grade,p=u['sku'],u['grade'],u['price']
    left=u['expires_at']-now
    text=f'{product(u)}({sku}) {grade}등급'
    if clearance:
        retail=u['list_price']
        return f'{text} 정가 {retail:,}→{p:,}원({(retail-p)*100//retail}%↓·남은 기한 {life(left)})'
    recent=prices.get('values',{}).get(sku,{}).get(grade,{})
    ref=recent.get('median_credits');cut=''
    if (0<=now-prices.get('updated_at',0)<=1200 and recent.get('window_hours')==6
            and recent.get('samples',0)>=3 and type(ref) in (int,float) and ref>p):
        pct=math.floor(100*(ref-p)/ref)
        if pct:cut=f' 시장 최근 거래가보다 {pct}% 쌈'
    if left<=43200:cut+=f' 기한 {life(left)}'
    return f'{text} {p:,}원'+cut


PRIORITY=('Gab7c8b3d','G02f9f99c','G0d8316fb','G045659e8','G82c2dc86',
          'G0746760c','G3c4127d8','G0467ce40','G08f8a849','G11a4a7fe','G2b27288a')
SHORT=dict(zip(PRIORITY,('계란20구','총각김치2kg','두절가자미','가자미특대','자반고등어','둥굴레차',
                        '백미쌀2kg','햅쌀5kg','새청무쌀','허브차','현미2kg')))

def short_offer(row):
    label=SHORT.get(row['sku']) or product(row)
    label=' '.join(label.split())[:18]
    return f"{label} {row['grade']} {row['price']:,}원"

def paired_reply(row,pool):
    category=tuple(' '.join(a.split()).casefold() for a in str(row.get('category') or '').split('>'))
    matches=[u for u in pool if category!=('',) and u['sku']!=row['sku'] and u['grade'] in ('A','B') and
             tuple(' '.join(a.split()).casefold() for a in str(u.get('category') or '').split('>'))==category]
    first=f"찾으시는 것 SUNGJINHO에 있습니다. {short_offer(row)}."
    if not matches:return first+' 말씀하시면 바로 결제서 드립니다.'
    other=min(matches,key=lambda u:(u['price'],u['grade'],u['sku']))
    return first+f"\n함께 살 수 있는 품목은 {short_offer(other)}입니다. 말씀하시면 바로 결제서 드립니다."

def multiline_window(now, policy):
    started = policy.get('starts_at', 0)
    return bool(started and now >= started and not policy.get('stop') and (int(now) // 3600 + 9) % 2 == 0)


def post_product(row, counts):
    sku, grade = row['sku'], row['grade']
    label = product(row)
    amount = f" {row['price']:,}원" if counts[(sku,grade)] >= 2 else ''
    return f"{label}({sku}) {grade}등급{amount}"


def ranked_post(rows,sales,now,prices,rank,tv,payday=False,lead_after=None,*,trial=None):
    prefix=rank or '[SUNGJINHO 집밥 가게]'
    if payday:prefix+=' ['+(payday if isinstance(payday,str) else '장날·월급날')+']'
    available=[u for u in rows if u.get('kind')=='food' and u['expires_at']-now>3600]
    counts={}
    display={}
    for u in sorted(available,key=lambda u:(u['price'],u['grade'],u['sku'])):
        key=(u['sku'],u['grade'])
        counts[key]=counts.get(key,0)+1
        if u['grade'] in ('A','B'):
            display.setdefault(u['sku'],u)
    if not display:return None
    core=('Gab7c8b3d','G02f9f99c','G5c96ee78','Gdd41552f')
    staples=tuple(sku for sku in core if sku in display)
    if lead_after in staples:
        index=staples.index(lead_after)+1
        staples=staples[index:]+staples[:index]
    long_items=tuple(sku for sku in PRIORITY[5:] if sku in display)
    rest=tuple(sorted(display.keys()-set(staples)-set(long_items),key=lambda sku:(-sales.get(sku,0),sku)))
    shown=list((*staples[:1],*long_items[:1],*staples[1:],*long_items[1:],*rest))[:6]
    if trial is None:
        try:trial=json.loads((Path('state')/'p5-forum-policy.json').read_bytes())
        except (OSError,ValueError):trial={}
    multiline=multiline_window(now,trial if isinstance(trial,dict) else {})
    lines=[post_product(display[sku],counts) for sku in shown]
    separator='\n' if multiline else ' · '
    lead_sep='\n' if multiline else ' '
    while lines and len(prefix+lead_sep+separator.join(lines))>240:
        lines.pop()
    if not lines:return None
    first=prefix+lead_sep+separator.join(lines)
    tails=[]
    if tv:tails.append(tv)
    sale=next((u for u in available if u['grade']=='C' and u['price']<u['cost'] and
              counts[(u['sku'],'C')]>=2 and
              (u.get('approved_below_cost') or u.get('reference')=='food_clearance')),None)
    if sale:tails.append('처분: '+post_line(sale,prices,now,True))
    tails.append('여러 품목 한 번에 말씀하시면 품목마다 결제서 드립니다.')
    c=sorted((u for u in available if u['grade']=='C' and counts[(u['sku'],'C')]>=2 and
              u.get('price')==u.get('owner_price')),
             key=lambda u:(u['sku']!=EGG,u['expires_at']))
    if c:
        u=c[0];left=u['expires_at']-now
        tails.append(f"알뜰: {product(u)}({u['sku']}) C등급 {u['owner_price']:,}원(남은 기한 {life(left)})")
    return '\n'.join([first,*tails])


def tv_post(rows):
    found=next((u for u in rows if u['sku']=='G7f82f04e' and u['grade']=='A' and u['price']==194000),None)
    if not found:return None
    return 'SUNGJINHO 메가TV 40인치(G7f82f04e) A등급 · 보증 24시간 · 194,000원. TV 40인치라고 말씀하시면 결제서를 드립니다.'

def run(args,kit):
    return {'name':product(args.get('row') or {})}
