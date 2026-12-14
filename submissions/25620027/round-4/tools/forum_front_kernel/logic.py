from pathlib import Path
import re
import time
import httpx

FRIDGE_LINE=re.compile(r'(?:\n| )?삼성 냉장고 RT31CG5624S9 298L B 449,000원 1대(?: — 게시판 최저가)?')


LOYAL_MAX_TEXT = '단골 최대 3.5%'

def loyal_max_copy(text, root, read):
    if not isinstance(text,str) or not text.strip() or LOYAL_MAX_TEXT in text.splitlines():
        return text
    active=read(root/'loyal-discount-113.json',{})
    if (isinstance(active,dict) and active.get('enabled') is True
            and active.get('tiers')==[[1,300],[4,310],[5,320],[6,330],[7,340],[8,350]]):
        return text+'\n'+LOYAL_MAX_TEXT
    return text


def fridge_footer(text,now,shop,current,get_posts,copy):
    if not text:return text
    base=FRIDGE_LINE.sub('',text).rstrip()
    try:
        eligible=current()
        if not copy['fridge_advertisement'](eligible):
            return base
        try:
            posts=[{**p,'thread':None} for p in get_posts()]
            lowest=copy['lowest_fridge'](posts,shop,now)
        except (OSError,ValueError,KeyError,TypeError,httpx.HTTPError):
            lowest=False
        line=copy['fridge_advertisement'](eligible,lowest)
        return f'{base}\n{line}' if base else line
    except (OSError,ValueError,KeyError,TypeError,httpx.HTTPError):
        return base


def latest_clearance(root,stock,refresh,rules,clock):
    stamp=clock()
    deals=rules['available'](root,stock,stamp)
    if not deals:
        current=refresh(stamp)
        stamp=clock()
        deals=rules['available'](root,current,stamp)
    return (deals[0] if deals else None),stamp


def operate(args,kit,c,now,layout,delivery,ranking,hooks):
    ROOT,SKU,TV,sources,active,priced,buyer_reply,card,festival=hooks
    read,save=delivery['read'],delivery['save']
    publish=delivery['delivery']
    path=ROOT/'home-forum.json';state=read(path,{})
    state['author']=kit.name
    if type(state.get('last_theme')) is not int and type(state.get('rank_last_theme')) is int:
        state['last_theme']=state['rank_last_theme']
    auth={'Authorization':'Bearer '+kit.token('shop')}
    op=args.get('op','heartbeat')
    def get(path,params=None):
        r=c.get(path,params=params,headers=auth if path=='/api/inventory' else None)
        r.raise_for_status()
        return r.json()
    if op=='refund_threads':
        receipts=read(ROOT/'refund-forum-receipts.json',{})
        return {'refund_posts':{k:r['post'] for k,r in receipts.items() if r.get('post')},'pending':False}
    rank_report=ranking['headline'](kit,c,now)
    ribbon=rank_report.get('text')
    posts=get('/api/forum',{'limit':100})
    pending=state.get('stage')
    if pending and op!='preview':
        return publish(c,auth,pending['text'],pending['thread'],posts,state,path,now)
    own=[p for p in posts if p.get('author')==kit.name and p.get('role')=='shop']
    recent=max([state.get('last_at',0),*(p['ts'] for p in own)])
    blocked=max(recent+300,state.get('blocked_until',0))
    queue=ROOT/'forum-thread-queue.json'
    command=args if op=='reply' else read(queue,{})
    if command and op!='preview':
        thread=command.get('thread')
        if type(thread) is not int or thread<=0:return {'error':'invalid thread'}
        answer,proof=delivery['owner_reply'](command,ROOT,delivery['thread_rows'](get,thread),kit.name)
        if proof:
            queue.unlink(missing_ok=True)
            return {'post':proof,'unchanged':True}
        if not answer:return {'error':'unconfirmed thread'}
        if command.get('uncertain'):return {'skipped':'previous_publish_unconfirmed','next_at':now+60}
        if now<blocked:
            save(queue,command)
            return {'queued':True,'next_at':blocked}
        result=publish(c,auth,*answer,posts,state,path,now)
        if result.get('post'):queue.unlink(missing_ok=True)
        return result
    if op=='reputation':
        _,n=delivery['reputation'](ROOT,kit.name,posts,now)
        return {'noted_mentions':n}
    owners=read(ROOT/'owner-prices.json',[])
    if isinstance(owners,dict):owners=[owners]
    if not isinstance(owners,list):owners=[]
    prices=read(ROOT/'prices.json',{})
    stock=active(get('/api/inventory'),now)
    chain=get('/api/chain')
    quote=sources('shop_quote')['price']
    rows=priced(stock,chain,owners,prices,quote,now)
    copy=sources('forum_front_copy')
    def footer(text):
        def current():
            recent=active(get('/api/inventory'),now)
            return priced(recent,chain,owners,prices,quote,now)
        return fridge_footer(text,now,kit.name,current,lambda:get('/api/forum',{'limit':100}),copy)
    if op != 'sync_tv_price':
        public=sources('forum_checkout_prices')['checkout_prices'](stock,chain,prices,quote,sources('shop_checkout_pricing'),
                               sources('shop_fulfill'),sources('shop_bargain')['decide'],ROOT,now,include_nonfood=True)
    specials=[]
    special_lines=[]
    if op!='sync_tv_price' and (ROOT/'cost-specials-156-158.json').is_file():
        try:
            module=sources('shop_live_disposal_price')
            specials=module['board_specials'](stock,chain,prices,quote,sources('shop_checkout_pricing'),
                                             sources('shop_bargain')['decide'],ROOT,int(now))
            special_lines=module['board_lines'](specials,int(now))
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            specials=[]
    chosen={(row['sku'],row['grade']):row for row in specials}
    if chosen:
        public_rows=[row for row in public if (row['sku'],row['grade']) not in chosen]
        by_unit={row['unit']:row for row in stock}
        public=public_rows+[{**by_unit[offer['unit']],'price':offer['price'],'forum_first_issue':True}
                            for offer in specials if offer['grade'] in ('A','B')]
    if op in ('card','card_stock','stock','rank_card'):
        lead=copy['card_lead'](public,now)
        def card_text(text,banner):
            local=ranking['card_text'](text,banner,lead=lead)
            card_setting=read(ROOT/'owner-card-lead-1206.json',{})
            if card_setting.get('enabled') is True and LOYAL_MAX_TEXT in local:
                return local
            return loyal_max_copy(local,ROOT,read)
        result=card(rows,{**ranking,'card_text':card_text},ribbon,layout['product'],read,save,now)
        if op!='stock':return result
    tv=next((f"TV 40인치 {u['price']:,}원" for u in rows if u['sku']==TV and
             (u['price']==194000 or u.get('approved_below_cost'))),None)
    if op=='sync_tv_price':return {'tv_exact':bool(tv),'text':tv}
    reply_rows=[u for u in public if u.get('forum_first_issue')]
    answer=buyer_reply(posts,reply_rows,kit.name,now,sources('shop_match'),layout['product'],layout.get('paired_reply'))
    leading=sorted(own,key=lambda p:p['ts'],reverse=True)
    last_normal=max([state.get('normal_at',0),*(p['ts'] for p in own if not p.get('thread'))])
    main_due=now-last_normal>=600 or bool(leading and leading[0].get('thread'))
    if answer and not main_due and op!='preview':
        if now<blocked:return {'pending_reply':answer[1],'next_at':now+30}
        text=footer(answer[0])
        return {**publish(c,auth,text,answer[1],posts,state,path,now),'thread':answer[1],'text':text}
    if op=='watch' and not main_due:return {'checked_buyer_posts':True,'next_at':now+30}
    if op not in ('heartbeat','resume','stock','preview','watch'):return {'error':'unknown forum operation'}
    timestamps=sorted(p['ts'] for p in posts)[-8:]
    spacing=max(300,0.8*(timestamps[-1]-timestamps[0])) if len(timestamps)>1 else 300

    h=read(ROOT/'r4-4b-public.json',{})
    sales=h.get('recent_own_sold',{}) if 0<=now-h.get('at',0)<=180 else {}
    village=get('/api/village')
    payday=festival(village,now)
    period=sources('shop_reply_alternatives')['recent_popular'](ROOT,kit,now)
    if period:sales={sku:len(period)-i for i,sku in enumerate(period)}
    text=copy['ranked_post']([u for u in public if u.get('kind')=='food' and (u['sku'],u['grade']) not in chosen],
                             sales,now,prices,ribbon,tv,payday,state.get('lead_sku'),
                             other_rows=[u for u in rows if (u['sku'],u['grade']) not in chosen])
    special_hour=int(now)//3600
    publish_specials=bool(special_lines) and (op=='preview' or state.get('cost_specials_hour')!=special_hour)
    if publish_specials:
        text='\n'.join([part for part in (text,*special_lines) if part])
    deal=None
    promotion=Path('tools/shop_clearance_rules/logic.py')
    if text and promotion.is_file():
        try:
            rules=sources('shop_clearance_rules')
            deal,checked_at=latest_clearance(ROOT,stock,lambda t:active(get('/api/inventory'),t),rules,time.time)
            if deal:
                text=text+'\n'+rules['line'](deal,checked_at)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            deal=None
    text=loyal_max_copy(footer(text),ROOT,read)
    if op=='preview':return {'text':text,'reply':answer[0] if answer else None,'tv_exact':bool(tv)}
    if not text or now<max(recent+(300 if main_due else min(600,spacing)),blocked):
        return {'next_at':now+30}
    result=publish(c,auth,text,None,posts,state,path,now)
    if result.get('post'):
        if deal is not None:
            from json import dumps
            with (ROOT/'clearance-56-events.jsonl').open('a') as stream:
                stream.write(dumps({'at':int(now),'kind':'forum_exposure','unit':deal['unit'],
                                    'sku':deal['sku'],'price':deal['price'],'post':result['post']})+'\n')
        if publish_specials:
            state['cost_specials_hour']=special_hour
        state['normal_at']=now
        first=SKU.search(text)
        if first:state['lead_sku']=first[0]
        save(path,state)
    return {**result,'text':text}

def run(args,kit):
    return {'mode':'five-minute forum publishing and live preview'}

# SUNGJINHO: 127 notification components, each kept in its original namespace.
def _forum_front_copy():
    import re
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


    FRONT_ORDER=('G08f8a849','G0467ce40','G0746760c','G02f9f99c','Gab7c8b3d')
    FRONT_NAMES={'G08f8a849':'새청무쌀 5kg','G0467ce40':'햅쌀 5kg','G0746760c':'둥굴레차',
                 'G02f9f99c':'총각김치 2kg','Gab7c8b3d':'계란 20구'}
    PUBLIC_CODE=re.compile(r'(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])',re.I)


    def preview_name(row):
        name=FRONT_NAMES.get(row['sku']) or product(row)
        name=PUBLIC_CODE.sub('',name)
        name=re.sub(r'\([^()]*\)|\[[^\[\]]*\]|【[^】]*】','',name)
        return ' '.join(re.sub(r'[()\[\]【】]','',name).split())[:20]


    INBOX37_FRIDGE='G4e4eabdb'
    INBOX37_FRIDGE_LINE="삼성 일반형 냉장고 RT31CG5624S9 298L · B등급 1대 · 470,000원 · 'G4e4eabdb' 또는 '냉장고'라고 말씀하시면 결제서"


    def appliance_line(rows):
        return INBOX37_FRIDGE_LINE if any(
            u.get('sku')==INBOX37_FRIDGE and u.get('grade')=='B' and u.get('price')==470000
            for u in rows
        ) else None

    FRIDGE='G4e4eabdb'
    FRIDGE_PRICE=449000
    MODEL=re.compile(r'(?<![A-Z0-9])(?:RT31[\s-]*CG5624[\s-]*S9|G4E4EABDB)(?![A-Z0-9])',re.I)
    CREDIT=re.compile(r'(?<![\d,.])(\d{1,3}(?:,\d{3})+|\d{4,})\s*(?:원|credits|크레딧)',re.I)
    NEW_PRODUCT=re.compile(r'\s+[·|]\s+|[;\n]')
    INACTIVE=re.compile(r'판매\s*완료|품절|판매\s*종료|구매\s*완료')


    def lowest_fridge(posts,author,now):
        if not isinstance(posts,list) or not author:
            return False
        offers={}
        for row in posts:
            shop=row.get('author')
            stamp=row.get('ts')
            if (row.get('role')!='shop' or row.get('thread') or not isinstance(shop,str)
                    or shop.casefold()==author.casefold() or type(stamp) not in (int,float)
                    or not 0<=now-stamp<=3600):
                continue
            text=str(row.get('text') or '')
            for match in MODEL.finditer(text):
                rest=NEW_PRODUCT.split(text[match.end():],maxsplit=1)[0]
                if INACTIVE.search(text[match.start():match.end()+len(rest)]):
                    continue
                prices={int(m.replace(',','')) for m in CREDIT.findall(rest)}
                if len(prices)!=1:
                    return False
                amount=next(iter(prices))
                if amount<=0:
                    return False
                offers[shop]=min(offers.get(shop,amount),amount)
        return bool(offers) and FRIDGE_PRICE<=min(offers.values())


    def fridge_advertisement(rows,lowest=False):
        if not any(u.get('sku')==FRIDGE and u.get('grade')=='B' and u.get('price')==FRIDGE_PRICE
                   for u in rows):
            return None
        line='삼성 냉장고 RT31CG5624S9 298L B 449,000원 1대'
        return line+(' — 게시판 최저가' if lowest else '')


    def representative_grades(rows, now):
        # The caller supplies unreserved rows priced by the checkout policy.
        unique = {}
        conflicting = set()
        for row in rows:
            unit = row.get('unit')
            expiry = row.get('expires_at')
            price = row.get('price')
            if (not isinstance(unit, str) or not unit or not row.get('sku')
                    or row.get('kind')!='food' or row.get('grade') not in ('A','B')
                    or row.get('status','stock')!='stock' or row.get('grade_eligible') is False
                    or type(expiry) not in (int,float) or expiry<=now+1800
                    or type(price) is not int or price<=0 or not preview_name(row)):
                continue
            old=unique.setdefault(unit,row)
            if (old['sku'],old['grade'],old['price'])!=(row['sku'],row['grade'],price):
                conflicting.add(unit)

        grouped={}
        for unit,row in unique.items():
            if unit not in conflicting:
                grouped.setdefault(row['sku'],{}).setdefault(row['grade'],[]).append(row)

        available={}
        for sku,grades in grouped.items():
            candidates=[]
            for grade,units in grades.items():
                first=min(units,key=lambda row:(not row.get('forum_first_issue'),row['price'],row['unit']))
                candidates.append((-len(units),first['price'],grade,first))
            available[sku]=min(candidates,key=lambda item:item[:3])[3]
        return available


    FEATURED_NAMES = {
        'G08f8a849': '새청무쌀 5kg',
        'G3c4127d8': '백미',
        'G0746760c': '둥굴레차',
    }


    def featured_offers(rows, now):
        chosen = {}
        for row in rows:
            sku, grade = row.get('sku'), row.get('grade')
            if (sku not in FEATURED_NAMES or row.get('kind') != 'food' or grade not in ('A','B')
                    or row.get('forum_first_issue') is not True or row.get('status','stock') != 'stock'
                    or type(row.get('expires_at')) not in (int,float) or row['expires_at'] <= now+1800
                    or type(row.get('price')) is not int or row['price'] <= 0):
                continue
            key = (sku,grade)
            prior = chosen.setdefault(key,row)
            if prior['price'] != row['price']:
                chosen[key] = {'price':None}
        order = {'B':0,'A':1}
        return [row for (sku,grade),row in sorted(chosen.items(),
                  key=lambda item:(list(FEATURED_NAMES).index(item[0][0]),order[item[0][1]]))
                  if row['price'] is not None]


    def price_line(row):
        name = FEATURED_NAMES.get(row['sku']) or preview_name(row)
        return f"{name} {row['grade']}등급 {row['price']:,}원"


    def card_lead(rows, now):
        offers = featured_offers(rows,now)
        return '오늘의 쌀·차: '+' · '.join(map(price_line,offers))+'.' if offers else ''


    def ranked_post(rows,sales,now,prices,rank,tv,payday=False,lead_after=None,*,trial=None,other_rows=(),fridge_lowest=False):
        available=representative_grades(rows,now)
        favored={sku:n for n,sku in enumerate(FRONT_ORDER)}
        ordered=sorted(available,key=lambda sku:(sku not in favored,favored.get(sku,0),-sales.get(sku,0),sku))
        prefix='[SUNGJINHO]'
        first=prefix
        shown=[]
        featured=featured_offers(rows,now)
        featured_skus={row['sku'] for row in featured}
        for u in [*featured,*(available[k] for k in ordered if k not in featured_skus)]:
            line=price_line(u)
            text=first+(' · ' if shown else ' ')+line
            if len(text)>240:continue
            first=text
            shown.append(u)
            if len({row['sku'] for row in shown})==6:break
        fridge=fridge_advertisement([*rows,*other_rows],fridge_lowest)
        if not shown:return (prefix+" "+fridge) if fridge else None
        # The forum exposes the first 240 code points. Keep product identifiers beyond that limit.
        extra='SKU '+' · '.join(f"{u['sku']} {str(u.get('name') or '').strip()[:50]}" for u in shown)
        tails=[extra,'여러 품목 한 번에 말씀하시면 품목마다 결제서 드립니다.']
        if rank:tails.append(rank)
        if payday:tails.append(payday if isinstance(payday,str) else '장날·월급날')
        if tv:tails.append(tv)
        if fridge:tails.append(fridge)
        safety=[u for u in other_rows if u.get('kind')=='food' and u.get('grade')=='C'
                and u.get('expires_at',0)-now>3600]
        for u in safety:
            if sum(q['sku']==u['sku'] for q in safety)>=2 and u.get('price')==u.get('owner_price'):
                tails.append(f"알뜰: {product(u)}({u['sku']}) C등급 {u['price']:,}원(남은 기한 {life(u['expires_at']-now)})")
                break
        return '\n'.join([first.ljust(240),*tails])


    def run(args,kit):
        return {'name':product(args.get('row') or {})}
    return locals()


def _forum_stock_copy():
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
    return locals()


def _forum_delivery():
    import hashlib,json,math,re
    GAP=300
    ORDER=re.compile(r'\bo-[0-9a-f]{12}\b',re.I)
    HASH=re.compile(r'0x[0-9a-f]{64}$',re.I)
    COMPLAINT=re.compile(r'불만|고장|불량|못\s*받|거부|결제\s*실패|환불.{0,12}(?:안|없|거절)')

    def read(path,default):
        try:return json.loads(path.read_bytes())
        except (OSError,ValueError):return default

    def save(path,value):
        tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(value,ensure_ascii=False)+'\n')
        tmp.replace(path)

    def fit_preview(text,thread):
        if thread is not None:return text
        first,newline,rest=text.partition('\n')
        if not newline or not rest.startswith('SKU ') or len(first)>=240:return text
        return first.ljust(240)+newline+rest

    def delivery(c,auth,text,thread,rows,state,path,now):
        text=fit_preview(text,thread)
        key=hashlib.sha256(json.dumps([thread,text],ensure_ascii=False).encode()).hexdigest()
        pending=state.get('stage') or {}
        if pending:
            found=next((r for r in rows if r.get('author')==state['author'] and r.get('thread')==pending['thread']
                        and r.get('text')==pending['text'] and r['ts']>=pending['attempt']-2),None)
            if not found:return {'skipped':'previous_publish_unconfirmed','next_at':now+60}
            state.update(stage=None,last_at=found['ts'],id=found['id'])
            save(path,state)
            return {'post':found['id'],'next_at':found['ts']+GAP,'recovered':True}
        state['stage']={'thread':thread,'text':text,'attempt':now,'key':key};save(path,state)
        body={'text':text} if thread is None else {'text':text,'thread':thread}
        result=c.post('/api/forum',headers=auth,json=body)
        if result.status_code==429:
            delay=now+math.ceil(result.json().get('wait',GAP))+1
            state.update(stage=None,blocked_until=delay);save(path,state)
            return {'skipped':'cooldown','next_at':delay}
        if 400<=result.status_code<500:
            state['stage']=None;save(path,state)
        result.raise_for_status()
        ident=result.json()['post']
        state.update(stage=None,last_at=now,id=ident)
        save(path,state)
        return {'post':ident,'next_at':now+GAP}
    def reply(row,name,observed,paid):
        if row.get('author')==name or row.get('role')=='market':return None
        text=str(row.get('text') or '')
        if name.casefold() not in text.casefold() or not COMPLAINT.search(text):return None
        match=ORDER.search(text)
        if not match:return None
        order=match.group(0).lower()
        journal=paid.get(order,{})
        receipt=journal.get('tx_hash','')
        if journal.get('status')=='paid' and HASH.fullmatch(receipt):
            return 'SUNGJINHO입니다. 원결제를 대조한 뒤 환불 송금을 완료했습니다. 환불 tx hash '+receipt
        market=observed.get(order,{})
        if market.get('broken') and market.get('settle'):
            return 'SUNGJINHO입니다. 시장의 고장 기록과 해당 주문의 정산을 확인했습니다. 원결제 내역을 대조한 뒤 처리 결과를 안내하겠습니다.'
        if market.get('settle'):
            return 'SUNGJINHO입니다. 해당 주문의 시장 정산을 확인했습니다. 말씀하신 문제는 주문 내역과 함께 확인하겠습니다.'
        return None

    def thread_rows(fetch,thread):
        current=thread-1
        rows=[]
        for _ in range(80):
            page=fetch('/api/forum',params={'since':current,'limit':100})
            if not page:return rows
            end=page[-1]['id']
            if end<=current:raise ValueError('forum cursor did not advance')
            rows.extend(x for x in page if x['id']==thread or x.get('thread')==thread)
            if len(page)<100:return rows
            current=end
        raise ValueError('incomplete thread history')

    def owner_reply(args,root,rows,name):
        thread,text=args.get('thread'),str(args.get('text') or '').strip()
        if type(thread) is not int or thread<=0 or not 1<=len(text)<=2000:return None,None
        if not any(r.get('id')==thread for r in rows):return None,None
        proof=next((r for r in rows if r.get('thread')==thread and r.get('author')==name and r.get('text','').strip()==text),None)
        if proof:return None,proof['id']
        return (text,thread),None

    def reputation(root,name,rows,now):
        path=root/'forum-reputation.json'
        state=read(path,{})
        paid=read(root/'refund-journal.json',{})
        observed=read(root/'refund-market-evidence.json',{}).get('orders',{})
        answered={r.get('thread') for r in rows if r.get('author')==name and r.get('role')=='shop'}
        candidate=None
        for r in rows:
            text=str(r.get('text') or '')
            if r.get('round')!=4 or not 0<=now-r.get('ts',0)<=86400:continue
            if r.get('author')==name or r.get('role')=='market':continue
            if name.casefold() not in text.casefold() or not COMPLAINT.search(text):continue
            state.setdefault('mentions',{})[str(r['id'])]=r['ts']
            if candidate is None and r['id'] not in answered and (message:=reply(r,name,observed,paid)):
                candidate=(message,r['id'])
        save(path,state)
        return candidate,len(state.get('mentions',{}))

    def run(args,kit):
        return {'min_interval_seconds':GAP}
    return locals()


def _forum_hour_rank():
    import runpy
    import fcntl,json,re,time
    from collections import Counter,defaultdict
    from pathlib import Path

    import httpx

    MARK=re.compile(r'^\[(?:최근 \d+시간 거래 1위|\d{2}~\d{2}시 [^\[\]\n]{1,28} 1위)\]\s*')
    COUNT=re.compile(r'^진열 \d+종(?:[.· ]+|$)')
    CTA='여러 품목을 한 번에 말씀하시면 품목마다 결제서를 드립니다.'
    OLD_CTA='품목만 말씀하시면 바로 결제서 드립니다.'
    NEW_CTA='찾는 품목과 등급을 말씀하시면 재고와 값을 확인해 서명된 결제서를 드립니다.'
    CARD_COPY='card-copy-110.json'
    STOCK_LINE='지금 살 수 있는 식품: '

    def norm(s):return str(s or '').strip().casefold().rstrip('/')

    def settlements(rows,own,shops):
        claims=defaultdict(set)
        claims[norm(own)].add(norm(own))
        for row in shops:
            name,url=norm(row.get('name')),norm(row.get('url'))
            if name:
                claims[name].add(name)
                if url:claims[url].add(name)
        suppliers=defaultdict(set)
        for row in rows:
            if row.get('round')!=4:continue
            d=row['data'];kind=row.get('kind')
            if kind=='join' and d.get('role')=='shop' and d.get('url') and d.get('name'):
                name=norm(d['name'])
                claims[norm(d['url'])].add(name);claims[name].add(name)
            if kind=='supply' and d.get('shop') and isinstance(d.get('units'),list):
                for unit in d['units']:
                    if isinstance(unit,str):suppliers[unit].add(norm(d['shop']))
        seen=set()
        for row in rows:
            if row.get('round')!=4 or row.get('kind')!='settle' or row['seq'] in seen:continue
            seen.add(row['seq'])
            d=row['data'];owners=claims[norm(d.get('shop'))];supplier=suppliers[d.get('unit')]
            if len(owners)==1 and (not supplier or supplier==owners):shop=next(iter(owners))
            elif len(supplier)==1 and (not owners or supplier<=owners):shop=next(iter(supplier))
            else:shop='?'
            yield row['ts'],shop,norm(d.get('sku'))

    def count_result(values,our_name,extra_unknown=0):
        other=max((n for shop,n in values.items() if shop not in (our_name,'?')),default=0)
        unknown=values.get('?',0)+extra_unknown
        own=values.get(our_name,0)
        return own,other,unknown,own>=2 and own>other+unknown

    def expanded(rows,own,shops,end):
        us=norm(own)
        starts=[r['ts'] for r in rows if r.get('round')==4 and r['ts']<end]
        oldest=int(min(starts,default=end-3600))//3600*3600
        hourly=defaultdict(Counter)
        for ts,shop,sku in settlements(rows,own,shops):
            if oldest<=ts<end:
                hourly[int(ts)//3600*3600][shop]+=1
        aggregate=Counter()
        report={'start':end-3600,'end':end,'text':None,'value':None,'checked':[]}
        for start in range(end-3600,oldest-1,-3600):
            aggregate.update(hourly[start])
            own_count,runner_up,unknown,won=count_result(aggregate,us)
            report['checked'].append({'start':start,'own':own_count,'runner_up':runner_up,'unresolved':unknown})
            if won:
                duration=(end-start)//3600
                report.update(start=start,text=f'[최근 {duration}시간 거래 1위]',value=own_count,
                              own_settles=own_count,runner_up=runner_up,unresolved_settles=unknown,
                              total_settles=sum(aggregate.values()))
        return report

    def summaries(rows,own,shops,catalog,start,end):
        data=expanded([r for r in rows if r['kind']!='settle' or start<=r['ts']<end],own,shops,end)
        label=data.get('text')
        return ((label[1:-1],data['value']) if label else None,
                data.get('own_settles',0),data.get('total_settles',0),data.get('unresolved_settles',0))

    def read(path,fallback):
        try:return json.loads(path.read_bytes())
        except (OSError,ValueError):return fallback

    def full_history(fetch):
        fetch=sealed()['ledger_get'](fetch,Path('state'))
        cursor=0;rows=[]
        for _ in range(120):
            batch=fetch('/api/ledger?after='+str(cursor))
            if not isinstance(batch,list):raise ValueError('invalid ledger page')
            for row in batch:
                if row['seq']<=cursor:raise ValueError('ledger cursor did not advance')
                cursor=row['seq']
                rows.append(row)
            if len(batch)<500:return rows
        raise ValueError('incomplete ledger')

    def save(path,data,temporary=None):
        stage=path.with_name(temporary) if temporary else path.with_suffix('.tmp')
        stage.write_text(json.dumps(data,ensure_ascii=False)+'\n')
        stage.replace(path)

    def stocked_skus(inventory,now):
        return len({u['sku'].casefold() for u in inventory['units']
                    if isinstance(u,dict) and isinstance(u.get('sku'),str) and u.get('unit')
                    and u.get('grade') in ('A','B','C') and u.get('status','stock')=='stock'
                    and ((u.get('kind')!='food' and u.get('expires_at') is None)
                         or type(u.get('expires_at')) in (int,float) and u['expires_at']>now)})

    def live_count(root,now):
        snapshot=read(root/'forum-card-inventory.json',{})
        value,stamp=snapshot.get('count'),snapshot.get('at')
        return value if type(value) is int and type(stamp) in (int,float) and 0<=now-stamp<=120 else None

    def headline(kit,client,now,root=Path('state'),recount=False):
        end=int(now)//3600*3600;path=root/'forum-hour-rank.json'
        with (root/'forum-hour-rank.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            report=read(path,{})
            if report.get('end')!=end or report.get('alias_version')!=4:
                report={'start':end-3600,'end':end,'text':None,'alias_version':4}
                try:
                    def fetch(uri):
                        response=client.get(uri);response.raise_for_status();return response.json()
                    rows=full_history(fetch)
                    shops=fetch('/api/shops')['shops']
                    report.update(expanded(rows,kit.name,[*shops,{'name':kit.name,'url':kit.shop_url}],end))
                except (OSError,httpx.HTTPError,ValueError,TypeError,KeyError,IndexError) as error:
                    report['error']=type(error).__name__
                save(path,report)
            count=live_count(root,now)
            if count is None:
                try:
                    stock=client.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')})
                    stock.raise_for_status()
                    count=stocked_skus(stock.json(),now)
                    save(root/'forum-card-inventory.json',{'at':now,'count':count})
                except (OSError,httpx.HTTPError,ValueError,TypeError,KeyError):
                    count=None
            decorate(root.parent/'card.json',report.get('text'),'card.tmp',count,root,now)
            return {**report,'stocked_skus':count}

    def current(root,now):
        report=read(root/'forum-hour-rank.json',{})
        value=report.get('text')
        end=int(now)//3600*3600
        return value if report.get('end')==end and isinstance(value,str) and MARK.fullmatch(value) else None

    def card_text(text,banner,count=None,root=Path('state'),*,lead=None):
        if count is None:count=live_count(Path('state'),time.time())
        enabled=strategy_on(root,'card_110',CARD_COPY)
        previous_lead=re.match(r'^오늘의 쌀·차: [^.\n]+\.',text.strip())
        if lead is None:
            lead=previous_lead.group() if previous_lead else ''
        clean=text.strip()[previous_lead.end():].lstrip() if previous_lead else text.strip()
        rest=COUNT.sub('',MARK.sub('',clean))
        for sentence in (CTA,OLD_CTA,NEW_CTA):
            rest=rest.replace(sentence,'')
        rest=rest.strip()
        header=' '.join(s for s in (lead,banner,f'진열 {count}종.' if count is not None else None,
                                   NEW_CTA if enabled else CTA) if s)
        if enabled:
            before,stock_label,tail=rest.partition(STOCK_LINE)
            names,stop,after=tail.partition('. ')
            stock=stock_label+names+stop.rstrip()
            if stock_label and len(header)+1+len(before)+len(stock)>300:
                rest=' '.join(part for part in (stock,before.strip(),after.strip()) if part)
        description=(header+(' '+rest if rest else ''))[:300]
        return description.rstrip() if enabled else description

    def decorate(path,banner,temporary=None,count=None,root=None,now=None):
        if not path.is_file():return False
        previous=read(path,{})
        text=previous.get('description')
        if not isinstance(text,str):return False
        if count is None and root is not None:count=live_count(root,now)
        revised=card_text(text,banner,count,root if root is not None else Path('state'))
        if revised==text:return False
        save(path,{**previous,'description':revised},temporary)
        return True

    def run(args,kit):
        with httpx.Client(base_url=kit.market,timeout=6,follow_redirects=False,trust_env=False) as client:
            return headline(kit,client,time.time(),recount=args.get('op')=='recount')


    SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


    def sealed():
        return runpy.run_path(str(SEALED_TOOL))


    def strategy_on(root, flag, marker):
        if not (root/'strategy-flags.json').is_file():
            return (root/marker).is_file()
        import runpy
        try:
            return runpy.run_path('tools/strategy_flags/logic.py')['enabled'](root,flag,marker)
        except (OSError, ValueError, TypeError, KeyError):
            return (root/marker).is_file()
    return locals()


def _forum_checkout_prices():
    import runpy

    def checkout_prices(units,chain,prices,quote,policy,fulfill,bargain,root,now,include_nonfood=False):
        request={'qty':1,'text':'한 개'}
        fees={'market_fee_bps':int(chain['market_fee_bps']),
              'network_fee_credits':(int(chain['network_fee_credits'])+1)//2,'now':now}
        inventory=[u for u in units if fulfill['sale_life'](u,request['text'],now)]
        sold=set(fulfill['read'](root/'market-sold-skus.json',{}).get('skus') or [])
        quoted={}
        for u in inventory:
            try:
                quoted[u['unit']]=policy['final_price'](u,request,prices,fees,quote,bargain,None,sold)
            except (TypeError,ValueError,KeyError):
                quoted[u['unit']]=None
        if (root/'reservation-discount-trial.json').is_file():
            book=runpy.run_path('tools/shop_reservation_trial_book/logic.py')
            discounts=book['books_for_sale'](root,now)
            if discounts:
                for u in inventory:
                    quoted[u['unit']]=book['public_price'](root,u,quoted.get(u['unit']),now,discounts)
        policy['monotonic_prices'](inventory,quoted)
        reservations=fulfill['read'](root/'checkout-reservations.json',{})
        groups={}
        for u in inventory:
            q=quoted.get(u['unit'])
            if (u['grade'] not in ('A','B') or (not include_nonfood and u.get('kind')!='food')
                    or not u.get('cert') or not q or q.get('near_disposal_45')
                    or reservations.get(u['unit'],{}).get('until',0)>now):
                continue
            groups.setdefault((u['sku'],u['grade']),[]).append({**u,'price':q['price']})
        rows=[]
        for group in groups.values():
            # The issuer takes the first-expiring unit within the chosen SKU and grade.
            group.sort(key=lambda u:(u.get('expires_at') or float('inf'),u['unit']))
            first=group[0]
            rows.extend({**u,'forum_first_issue':u is first} for u in group)
        return rows

    def run(args,kit):
        return {'mode':'same checkout pricing and live unheld inventory'}
    return locals()


def part(name):
    components = {
        "forum_front_copy": _forum_front_copy,
        "forum_stock_copy": _forum_stock_copy,
        "forum_delivery": _forum_delivery,
        "forum_hour_rank": _forum_hour_rank,
        "forum_checkout_prices": _forum_checkout_prices,
    }
    return components[name]()

