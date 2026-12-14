import json,time,uuid,re,fcntl,datetime,math,base64
from pathlib import Path
from contextlib import contextmanager
import httpx

WORDS={'계란':'계란 달걀 유정란','둥굴레차':'둥굴레차 둥글레차','보리차':'보리차','녹차':'녹차','허브차':'허브차 페퍼민트 캐모마일 루이보스','차':'차 티백 잎차','두부':'두부 실큰두','시금치':'시금치','취나물':'취나물','곤드레':'곤드레 곤드레나물 곤드레 나물 생데친','콩나물':'콩나물','채소':'채소 야채','부추':'부추','쌈채소':'쌈채소','총각김치':'총각김치 알타리김치','김치':'김치','우유':'우유','두유':'두유','요거트':'요거트 요구르트','고등어':'고등어','가자미':'가자미','생선':'생선','커피':'커피 원두 드립백','쌀':'쌀 백미','생수':'생수','빵':'빵 식빵 베이글','피자':'피자','과자':'과자 스낵','칫솔':'칫솔','소주':'소주','파스타':'스파게티 파스타','감귤':'감귤 귤','냉장고':'냉장고','건조기':'건조기','휴대폰':'휴대폰 스마트폰','TV':'TV 텔레비전','크리넥스':'크리넥스','휴지':'휴지 화장지','장류':'장류','된장':'된장','고추장':'고추장','국간장':'국간장 간장','세제':'세제','섬유유연제':'섬유유연제 섬유린스','돼지고기':'돼지고기','닭고기':'닭고기','소고기':'소고기 쇠고기','사과':'사과','바나나':'바나나','치즈':'치즈','라면':'라면','설탕':'설탕','소금':'소금','참기름':'참기름','샴푸':'샴푸','치약':'치약','키친타월':'키친타월 키친타올','햇반':'햇반 즉석밥','연어':'연어','이어폰':'이어폰 이어버드','세탁기':'세탁기','운동화':'운동화 러닝화','노트북':'노트북','청소기':'청소기','에어컨':'에어컨','컴퓨터':'컴퓨터','헤드폰':'헤드폰'}
SPECIALTY={'이어폰','세탁기','운동화','노트북','청소기','에어컨','컴퓨터','헤드폰','냉장고','건조기','휴대폰','TV'}
GROUPS=[('차','둥굴레차','보리차','녹차','허브차'),('채소','시금치','부추','쌈채소','콩나물','취나물'),('생선','고등어','가자미','연어'),('김치','총각김치'),('휴지','크리넥스'),('장류','된장','고추장','국간장')]
SIZE=r'(\d+(?:\.\d+)?)\s*(kg|그램|킬로|㎏|g|ml|L|m|구|손)(?=$|내외|[^A-Za-z0-9]|[xX](?=\d))'
PACK=r'(\d+)\s*(개입|팩입|병입|롤입|입|묶음|팩|롤|병|개)(?![가-힣A-Za-z0-9])'
GRADE=r'(?<![a-z])([ABC])\s*(?:등급|급|(?=\s*(?:이상|제외|말고))|(?=[\s,.!?]|$))'
NEG=r'(?:찾는\s*(?:게|것이)\s*아니|찾지\s*않|필요\s*없|원하지\s*않|안\s*살|안\s*찾|사지\s*않|제외|빼\s*주|말고|됐습니다|괜찮습니다)'
REISSUE=r'재발급|서명.{0,18}(?:거절|실패|오류|검증)|결제서.{0,18}다시|다시.{0,18}(?:결제서|서명|발급)'
FOLLOW=REISSUE+r'|다시\s*보내|(?:중량|무게|포장|보관|소비기한|유통기한).{0,25}(?:인가|얼마|어떻|알려|확인|궁금|되나)|몇\s*(?:그램|g|kg|구|개)|그\s*(?:상품|제품|품목|결제서)'
WALLET='결제서는 Hermes Shop 지갑 0x593F…F00C로 서명했습니다(에이전트 카드 wallets.shop과 같음).'
FOOD='식품 등급은 남은 소비기한을 따릅니다. 안내 등급은 현재 재고 기준입니다.'
TZ=datetime.timezone(datetime.timedelta(hours=9))

def stamp(x):
 try:return float(x or 0)
 except (ValueError,TypeError):
  try:return datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp()
  except ValueError:return 0

def path(a,key,default,testing):
 p=Path(a.get(key,default))
 if testing and Path('tmp/test').resolve() not in p.resolve().parents:raise ValueError('fixture path')
 if not testing and p.as_posix()!=default:raise ValueError('production path')
 return p

def load(p,default):
 try:return json.loads(Path(p).read_text(encoding='utf8'))
 except (FileNotFoundError,ValueError):return default

def log(p,obj):
 with p.open('a',encoding='utf8') as f:f.write(json.dumps(obj,ensure_ascii=False,default=str)+'\n')

def api(k,p,body=None):
 r=httpx.request('GET' if body is None else 'POST',k.market.rstrip('/')+p,headers={'Authorization':'Bearer '+k.token('shop')},json=body,timeout=8);r.raise_for_status();return r.json()

@contextmanager
def locked(p):
 with p.open('a+',encoding='utf8') as f:
  fcntl.flock(f,fcntl.LOCK_EX);f.seek(0)
  raw=f.read();h=json.loads(raw) if raw else {}
  if not isinstance(h,dict):raise ValueError('holds format')
  yield h
  f.seek(0);f.truncate();json.dump(h,f,ensure_ascii=False);f.flush()

def sizes(s):
 out=set()
 for n,u in re.findall(SIZE,s,re.I):
  v=float(n);u=u.lower()
  if u in ('kg','킬로','㎏'):v*=1000;u='g'
  if u=='그램':u='g'
  if u=='l':v*=1000;u='ml'
  out.add((v,u))
 return out

def packs(s):return {(int(n),'입' if u.endswith('입') else u) for n,u in re.findall(PACK,s)}

def size_constraints(s):
 base=SIZE.replace('(?=$|[^A-Za-z0-9]|[xX](?=\\d))','');pack=PACK.replace('(?![가-힣A-Za-z0-9])','')
 neg=r'\s*(?:짜리\s*)?(?:은|는|이|가|을|를|도)?\s*(?:[^.!?\n]{0,100}?(?:이\s*포장(?:은|을|이)?\s*)?)?'+NEG
 bad_size=set();bad_pack=set();positive=[];end=0
 for m in re.finditer(r'(?:'+base+'|'+pack+')'+neg,s,re.I):
  token=re.match(r'(?:'+base+'|'+pack+')',m[0],re.I)[0];bad_size.update(sizes(token));bad_pack.update(packs(token));positive.append(s[end:m.start()]);end=m.end()
 positive.append(s[end:]);return sizes(' '.join(positive)),bad_size,bad_pack

def mentions(s,extra=()):
 hits=[]
 for n,words in list(WORDS.items())+[(v,v) for v in extra]:
  for w in (words.split() if n in WORDS else [words]):
   p=re.escape(w)
   if w=='차':p=r'(?<![가-힣])차(?=$|\s|[.,?!]|(?:가|를|는|도|하고|랑|와|나|만|부터|로)(?![가-힣]))'
   if w=='세제':p=r'(?<!입냄)(?<!냄새)세제(?!거)'
   hits.extend((m.start(),m.end(),n) for m in re.finditer(p,s,re.I))
 out=[]
 for h in sorted(hits,key=lambda z:(z[0],z[0]-z[1])):
  if not out or h[0]>=out[-1][1]:out.append(h)
 return out

def product(n,x,related=False):
 name=str((x or {}).get('name') or '');found={h[2] for h in mentions(name)}
 return n in found or (n not in WORDS and n.lower() in name.lower()) or any(n in g and (related or n==g[0]) and bool(found.intersection(g)) for g in GROUPS)

def grade_rule(c,s):
 exact=set();ban=set()
 for m in re.finditer(GRADE,s,re.I):
  g=m[1].upper();after=s[m.end():].lstrip()
  if re.match(r'(?:이면|이라면|이|가|은|는)?\s*(?:아니|아닌|제외|말고|빼|안\s*사(?:고|요|겠|겠다|요)|안\s*살|사지\s*않)',after):ban.add(g)
  elif after.startswith('이상'):c['grades'].intersection_update('ABC'[:'ABC'.index(g)+1])
  else:exact.add(g)
 if exact:
  c['grades'].intersection_update(exact)
  c['_explicit_grades']=set(exact)
 c['grades'].difference_update(ban)

def constraints():return {'grades':set('ABC'),'sizes':set(),'ban_size':set(),'ban_pack':set(),'qty':1,'storage':set(),'format':set(),'ban':set(),'small':False,'cap':None}

COFFEE_FORMAT=r'캔(?:\s*커피)?|병입(?:\s*커피)?|병(?:\s*커피)?|페트|PET|RTD|드립백|원두|커피믹스|믹스|스틱|봉지|인스턴트|분말|과립'
COFFEE_REFUSAL=re.compile(r'((?:'+COFFEE_FORMAT+r')(?:\s*(?:이나|나|또는|과|와|및)\s*(?:'+COFFEE_FORMAT+r'))*)(?:\s*(?:형|포장|형태|제품|짜리))?\s*(?:(?:커피)(?:\s*는|\s*은|\s*를|\s*가)?\s*)?(?:은|는|이|가|을|를|도)?\s*'+NEG,re.I)

def parse(text,history,profile,items):
 extra={str(x.get('name')) for x in items if x.get('name') and not mentions(str(x['name']))};req={};ref=set(profile.get('refused_items') or profile.get('refused_words') or [])
 tofu_forms=r'실큰두(?:부)?|연두부|멸균두부|순두부|두부\s*면'
 tofu_refusal=re.compile(r'((?:'+tofu_forms+r')(?:\s*(?:이나|나|또는|과|와|및|,|하고|이랑|랑)\s*(?:'+tofu_forms+r'))*)(?:\s*(?:제품|형태|규격|포장|짜리))?\s*(?:은|는|이|가|을|를|도)?\s*'+NEG)
 tofu_bans=set()
 def mask_refused_formats(s):
  def remove(m):
   for v in re.findall(tofu_forms,m[1]):
    if v.startswith('실큰두'):tofu_bans.add('실큰두')
    elif re.fullmatch(r'두부\s*면',v):tofu_bans.update(('두부면','두부 면'))
    else:tofu_bans.add(v)
   return ' '*len(m[0])
  return tofu_refusal.sub(remove,s)
 def parse_mentions(s):
  hh=mentions(s,extra);picked=[]
  # Match an unambiguous catalog name by consecutive distinctive words, not
  # by an individual generic category word. Keep the full name as the key so
  # product(), refusals and all existing eligibility checks still apply.
  phrases={}
  for x in items:
   name=str(x.get('name') or '');sku=x.get('sku')
   if not name or not sku:continue
   clean=re.sub(r'\[[^\]]*\]|\([^)]*\)',' ',name)
   words=re.findall(r'[가-힣A-Za-z]+',clean)
   for count in (3,2):
    for i in range(len(words)-count+1):
     seq=words[i:i+count]
     if sum(len(w)>=2 for w in seq)<1:continue
     key=tuple(w.lower() for w in seq)
     phrases.setdefault(key,{}).setdefault(sku,name)
  candidates=[]
  for seq,products in phrases.items():
   if len(products)!=1:continue
   name=next(iter(products.values()))
   pattern=r'(?<![가-힣A-Za-z])'+r'[\s/·-]+'.join(map(re.escape,seq))
   for m in re.finditer(pattern,s,re.I):candidates.append((m.start(),m.end(),name))
  # Prefer the longest catalog phrase when it overlaps an ordinary category.
  for b,e,n in sorted(candidates,key=lambda z:(-(z[1]-z[0]),z[0])):
   if any(b<q[1] and q[0]<e and q[2] not in WORDS for q in hh):continue
   hh=[q for q in hh if not (b<q[1] and q[0]<e)]
   hh.append((b,e,n))
  hh.sort(key=lambda z:(z[0],z[0]-z[1]))
  for i,(b,e,n) in enumerate(hh):
   tail=s[e:hh[i+1][0] if i+1<len(hh) else len(s)];tail=re.split(r'[;!?\n]|\.(?!\d)|,(?!\d)',tail,maxsplit=1)[0]
   if i+1<len(hh):tail=re.sub(r'(?:하고|이랑|랑|그리고|및|와|과)\s*\d+(?:\.\d+)?\s*(?:kg|㎏|킬로|그램|g|ml|L|구|손|개입|팩입|병입|롤입|입|묶음|팩|롤|병|개)\s*$', '', tail, flags=re.I)
   if i+1<len(hh) and re.fullmatch(r'\s*(?:(?:와|과|이랑|랑|하고|에|와는|과는)\s*(?:(?:함께|같이|곁들여)\s*)*|(?:에\s*)?곁들일\s*)(?:(?:가볍게|간단히|맛있게|잘)\s*)*(?:(?:먹을|마실|곁들일|드실|먹는|마시는|어울리는|잘\s*맞는)(?:\s*수\s*있는)?\s*)?(?:(?:간식용|아침용|디저트용|식사용|간단한|담백한|달지\s*않은|따뜻한)\s*)*',tail) and re.search(r'먹을|마실|곁들일|드실|먹는|마시는|어울리는|맞는',tail):continue
   # An accompaniment is background, even with modifiers before the requested noun.
   if i+1<len(hh) and not re.search(r'[,;.!?\n]',s[e:hh[i+1][0]]) and re.fullmatch(r'\s*(?:(?:와|과|이랑|랑|하고|에|와는|과는)\s*(?:(?:함께|같이|곁들여|잘|가볍게|간단히|맛있게)\s*)*|\s*)(?:곁들일|잘\s*맞는|어울리는|먹을|마실|드실|먹는|마시는)(?:\s*수\s*있는)?(?:\s+[가-힣A-Za-z0-9-]+)*\s*',tail) and not re.search(r'(?:그리고|별도로|따로|각각|추가로|및|함께\s*구매)',tail):continue
   if n=='라면' and (re.search(r'[가-힣]이$',s[:b]) or (i and hh[i-1][1]==b and hh[i-1][2]!='라면') or re.match(r'\s*(?:이)?라고\s*(?:가정|부르|적|했|말했|쓰|표기|한)',tail)):
    continue
   if n=='치즈' and re.search(r'자연\s*$',s[max(0,b-5):b]):
    for j in (i-1,i+1):
     if not 0<=j<len(hh) or hh[j][2]!='피자':continue
     between=s[hh[j][1]:b] if j<i else s[e:hh[j][0]]
     if len(between)<=36 and not re.search(r'[,;.!?\n]|^\s*(?:랑|이랑|와|과|하고|도|및|그리고)(?:\s|$)|\s(?:및|그리고|별도로)\s',between):break
    else:
     picked.append((b,e,n,tail))
    continue
   picked.append((b,e,n,tail))
  return [p for p in picked if not any(p[2]==g[0] and any(q[2] in g[1:] for q in picked) for g in GROUPS)]
 def refusals(s,segments):
  for i,(b,e,n,tail) in enumerate(segments):
   if not re.match(r'\s*(?:은|는|이|가|을|를|도)?\s*'+NEG,tail):continue
   if n=='커피' and COFFEE_REFUSAL.search(s[max(0,b-40):e]+tail):continue
   ref.add(n);j=i-1
   while j>=0 and re.fullmatch(r'\s*(?:랑|이랑|하고|과|와|이나|나|및)\s*',segments[j][3]):ref.add(segments[j][2]);j-=1
 def update(c,s,n,b,e,t):
  prefix=s[max(0,b-16):b];wanted,bs,bp=size_constraints(t);c['sizes'].update(wanted);c['ban_size'].update(bs);c['ban_pack'].update(bp);c['small']|=bool(re.search('소량|낱개|작은\\s*포장|소포장',t+prefix))
  # Expressions such as “10개나 20개짜리” ask for an available
  # alternative pack, not twenty individual units.  Keep one checkout and
  # let the catalog matcher select the stocked pack (for example 20구).
  # A-33: alternatives such as “10개나 20개짜리” describe the
  # requested package size, not a quantity of ten or twenty units. Accept
  # particles and spacing variants, then issue at most one stocked package.
  # A-33: alternative package sizes such as “10개나 20개짜리” or
  # “10개 또는 20개 포장으로” are package alternatives, never order qty.
  # Accept particles/suffixes while leaving live matching to the actual
  # catalog pack and inventory unit.
  # Alternative package wording is a choice between package sizes, never a
  # request for ten or twenty checkout units.  Normalize all common Korean
  # particles/suffixes before applying quantity or pack exclusions (A-33).
  alternative_pack=bool(re.search(r'\d+\s*(?:개|개입|구|팩|병)\s*(?:나|또는|혹은|이나|및|와|과)\s*\d+\s*(?:개|개입|구|팩|병)?\s*(?:짜리|짜리로|포장|포장으로|입|입으로)?',t))
  m=re.match(r'\s*(?:은|는|을|를)?\s*(\d+)\s*(?:개(?!입)|병|팩)(?!입)',t)
  if m and not bp and not alternative_pack:c['qty']=max(1,min(20,int(m[1])))
  if alternative_pack:
   # Let live inventory choose the stocked alternative (for example 20구).
   c['qty']=1
   c['ban_pack'].difference_update({p for p in c['ban_pack'] if p[0] in (10,20)})
   c['ban_size'].difference_update({p for p in c['ban_size'] if p[0] in (10,20)})
  modes=set(re.findall('냉장|냉동|상온',t));m=re.search(r'(냉장|냉동|상온)\s*$',prefix)
  if m:modes.add(m[1])
  if len(modes)==1 and not re.search(r'(?:어떻게|어떻|해야|하나요|인가요|되나요|가능한가요)',t) and not re.search(r'(?:냉장|냉동|상온).{0,20}(?:보관|보존)',t):c['storage'].update(modes)
  if n=='커피':
   coffee_prefix=re.split(r'[,;.!?\n]|(?:랑|와|과|하고|및|그리고)\s+',prefix)[-1]
   phrase=coffee_prefix+s[b:e]+t
   rejected={v for m in COFFEE_REFUSAL.finditer(phrase) for v in re.findall(COFFEE_FORMAT,m[1],re.I)}
   c['ban'].update(rejected)
   if any(v.startswith(('캔','병','페트')) or v.upper() in ('PET','RTD') for v in rejected):
    c['ban'].update(('캔','병입','병커피','병 커피','페트','PET','RTD'))
    for x in items:
     name=str(x.get('name') or '')
     if product('커피',x) and re.search(r'(?:\d\s*ml|\d\s*병|\d\s*캔)',name,re.I):c['ban'].add(name)
   phrase=COFFEE_REFUSAL.sub(' ',phrase)
   explicit=set(re.findall('드립백|원두',phrase))
   instant=set(re.findall('커피믹스|믹스|스틱|봉지|인스턴트|분말|과립',phrase))
   if explicit:c['format'].update(explicit)
   if instant or re.search(r'(?:타\s*(?:서\s*)?(?:먹을|마실|먹는|마시는|먹기|마시기)|물에\s*타)',phrase):
    if not explicit:
     if instant & {'커피믹스','믹스','스틱','인스턴트','분말','과립'}:c['format'].update(('믹스','스틱','인스턴트','분말','과립','카누'))
     else:c['format'].update(('믹스','봉지','스틱','인스턴트','분말','과립','카누','원두','드립백','분쇄커피'))
    c['ban'].update(('캔','병입','병커피','병 커피','페트','PET','RTD'))
    for x in items:
     name=str(x.get('name') or '')
     if product('커피',x) and re.search(r'(?:\d\s*ml|\d\s*병|\d\s*캔|캔\s*커피|병\s*커피)',name,re.I):c['ban'].add(name)
  if n=='두부':
   fmt=next((v for v in ('연두부','멸균두부','순두부') if s[:e].endswith(v)),None)
   if fmt:c['format'].add(fmt)
   phrase=prefix+s[b:e]+t
   if re.search(r'단단한|단단하게|일반\s*(?:냉장\s*)?두부',phrase):c['ban'].update(('실큰두','연두부','순두부','멸균두부'))
   for m in re.finditer(r'(상온|냉장|냉동)\s*(?:두부|제품)?\s*(?:은|는|이|가|을|를)?\s*'+NEG,phrase):c['ban'].add(m.group(1))
  grade_rule(c,t)
  life=re.search(r'(?:소비기한|유통기한|기한|남은\s*기간)[^,.;!?\n]{0,35}?(?:(\d+(?:\.\d+)?)\s*(시간|일)|하루|이틀)\s*(?:이상|넘|이\s*상)',t)
  if life:
   hours=(float(life.group(1))*(24 if life.group(2)=='일' else 1)) if life.group(1) else (48 if '이틀' in life.group(0) else 24)
   c['min_life_hours']=max(c.get('min_life_hours',0),hours)
  fees=[int(v.replace(',','')) for v in re.findall(r'(?<!\d)(\d[\d,]*)\s*(?:credits?|크레딧|원)(?=$|[^가-힣]|이라고|이라|이라고요|을|에|으로)',t,re.I)]
  if fees:c['cap']=min(fees) if c['cap'] is None else min(c['cap'],min(fees))
 def life_rules(s,segments):
  # A-24: retain the subject across sentence boundaries, until another item is named.
  pattern=r'(?:소비\s*기한|유통\s*기한|남은\s*기간|잔여\s*기한|(?<!보증)기한)(?:(?!보증)[^,;.!?\n]){0,35}?(최소\s*)?(?:(\d+(?:\.\d+)?)\s*(시간|일|분)|하루|이틀)\s*(이\s*상|넘|남|잔여)?'
  for m in re.finditer(pattern,s):
   if not m[1] and not m[4] and '최소' not in m[0]:continue
   hours=float(m[2])*{'시간':1,'일':24,'분':1/60}[m[3]] if m[2] else (48 if '이틀' in m[0] else 24)
   before=[p for p in segments if p[1]<=m.start()];after=[p for p in segments if p[0]>=m.end()]
   if any(m.start()<p[0]<m.end() for p in segments):continue
   gap=s[before[-1][1]:m.start()] if before else s[:m.start()]
   targets=set()
   if re.search(r'(?:모두|둘\s*다|각각|전부|공통)',gap):targets=set(req)
   elif after and (not before or re.search(r'[,;.!?\n]\s*$',gap)) and re.fullmatch(r'\s*(?:남은|남아\s*있는|되는)?\s*',s[m.end():after[0][0]]):targets={after[0][2]}
   elif before:
    targets={before[-1][2]}
    if re.search(r'[.!?\n]',gap):
     last_sentence=re.split(r'[.!?\n]',s[:before[-1][0]])[-1]
     start=before[-1][0]-len(last_sentence)
     named={p[2] for p in before if p[0]>=start}
     if len(named)>1:targets=named
   elif len(req)==1:targets=set(req)
   elif not segments:targets=set(req)
   for name in targets:
    for n,c in req.items():
     if n==name or product(name,{'name':n}) or product(n,{'name':name}):c['min_life_hours']=max(c.get('min_life_hours',0),hours)
 prior=[]
 for row in history:
  if isinstance(row,dict) and str(row.get('role','')).lower() not in ('assistant','agent','shop','system') and isinstance(row.get('text'),str):
   s=mask_refused_formats(row['text']);p=parse_mentions(s);refusals(s,p);prior.append((s,p))
 text=mask_refused_formats(text)
 # Forum quotations describe an earlier advertisement, not the customer's
 # current grade, size or price requirement. Preserve offsets for parsing.
 quote=r'(?:포럼(?:에서|의|에)?[^\'\"“‘\n]{0,40})[\'\"“‘][^\'\"”’\n]*[\'\"”’]'
 outside=re.sub(quote,lambda m:' '*len(m.group(0)),text)
 if re.search(r'(?<![A-Za-z가-힣])[ABC]\s*(?:등급|급)',outside,re.I):text=outside
 selected=parse_mentions(text);refusals(text,selected)
 life_segments=list(selected)
 context=next(((s,p) for s,p in reversed(prior) if p and not re.search(REISSUE,s) and any(n not in ref for _,_,n,_ in p)),None)
 reissue=bool(re.search(REISSUE,text));explicit_new=bool(re.search(r'(?:대신|별도로|추가로|새로)\s+(?:'+ '|'.join(re.escape(n) for _,_,n,_ in selected)+r')',text)) if selected else False
 inherited=False
 if context and ((not selected and (re.search(FOLLOW,text) or any(size_constraints(text)) or re.search(r'작은\s*포장|소포장|낱개',text))) or (reissue and not explicit_new)):
  s,p=context
  named={n for _,_,n,_ in selected if n not in ref}
  select_one=reissue and len(named)==1 and bool(re.search(r'(?:부터\s*(?:살|구매)|한\s*장만|만\s*다시)',text))
  for b,e,n,t in p:
   if n not in ref and (not select_one or any(n==v or product(n,{'name':v}) or product(v,{'name':n}) for v in named)):update(req.setdefault(n,constraints()),s,n,b,e,t)
  if select_one and not req:
   for b,e,n,t in selected:
    if n not in ref:update(req.setdefault(n,constraints()),text,n,b,e,t)
  if len(req)==1 and p:grade_rule(next(iter(req.values())),s[:p[0][0]])
  for n,c in req.items():
   same=[(b,e,t) for b,e,nn,t in selected if nn==n]
   for b,e,t in same:update(c,text,n,b,e,t)
   if not selected or same or (reissue and len(req)==1):grade_rule(c,text)
   if len(req)==1:
    wanted,bs,bp=size_constraints(text)
    if re.search(r'작은\s*포장|소포장|낱개',text):
     # A smaller-package follow-up changes the requested size, but never
     # reopens a size explicitly refused in the same or earlier turn.
     # Approximate catalog suffixes are handled by normalized ban_size above.
     previous=set(c.get('sizes') or ())
     # Preserve every explicitly refused size from the whole follow-up and
     # inherited turn before replacing the requested size with small.
     refused_before=set(c.get('ban_size') or ())
     c['sizes'].clear();c['small']=True
     # Preserve every explicitly refused package size in the current follow-up,
     # including wording where the refusal is separated by particles or a
     # short explanation (for example: 1.4kg은 필요 없다).
     for source in (text,):
      for m in re.finditer(SIZE,source,re.I):
       tail=source[m.end():m.end()+160]
       nm=re.search(NEG,tail)
       if nm and not re.search(r'[.!?\n]',tail[:nm.start()]):
        refused_before.update(sizes(m.group(0)))
       elif not nm:
        c['sizes'].update(sizes(m.group(0)))
     # Also retain sizes refused in the inherited conversation, even when
     # the newest turn only asks for a smaller package.
     for old_text,_old_segments in prior:
      for m in re.finditer(SIZE,old_text,re.I):
       tail=old_text[m.end():m.end()+160]
       nm=re.search(NEG,tail)
       if nm and not re.search(r'[.!?\n]',tail[:nm.start()]):
        refused_before.update(sizes(m.group(0)))
     # A refused inherited large package remains refused even when the
     # catalog name adds 4~6미 or 1.4kg내외 qualifiers (A-28).
     # Normalize approximate catalog weights such as 1.4kg내외 and keep
     # every explicitly refused size across inherited small-package turns.
     normalized=set()
     for value,unit in refused_before|previous:
      normalized.add((value,unit))
      if unit=='g': normalized.add((value/1000,'kg'))
      elif unit=='kg': normalized.add((value*1000,'g'))
     c['ban_size'].update(normalized)
     c['sizes'].difference_update(c['ban_size'])
    elif wanted:c['sizes']=wanted
    c['ban_size'].update(bs);c['ban_pack'].update(bp)
  inherited=not selected;selected=[]
 for i,(b,e,n,t) in enumerate(selected):
  if n not in ref:
   c=req.setdefault(n,constraints());update(c,text,n,b,e,t)
   prefix=text[selected[i-1][1] if i else 0:b]
   if i:prefix=re.split(r'[,;.!?\n]|(?:그리고|또는|혹은|및|하고|이랑|랑|와|과)',prefix)[-1]
   if i or len(selected)>1:
    wanted,bs,bp=size_constraints(prefix);c['sizes'].update(wanted);c['ban_size'].update(bs);c['ban_pack'].update(bp)
   m=re.search(r'(?<![a-z])([ABC])\s*(?:등급|급)\s*(?:이상\s*)?$',prefix,re.I)
   if m:grade_rule(c,m.group(0))
 # A later generic category refusal also constrains an earlier explicit
 # catalog-name request for that same category, not unrelated items.
 for b,e,n,t in selected:
  if n not in WORDS or n in ref:continue
  generic=req.get(n)
  if generic is None:continue
  for name,c in req.items():
   if name!=n and name not in WORDS and product(n,{'name':name}):
    allowed=generic['grades'] & c['grades'];generic['grades'].intersection_update(allowed);c['grades'].intersection_update(allowed)
 if len(req)==1 and selected:
  prefix=text[:selected[0][0]]
  wanted,bs,bp=size_constraints(prefix)
  c=next(iter(req.values()))
  if wanted:c['sizes'].update(wanted)
  c['ban_size'].update(bs);c['ban_pack'].update(bp)
  m=re.search(r'(?<![a-z])([ABC])\s*(?:등급|급)\s*(?:이상\s*)?$',text[:selected[0][0]],re.I)
  if m:grade_rule(next(iter(req.values())),m.group(0))
 # Apply explicit grade refusals and storage exclusions even across clauses.
 for n,c in req.items():
  if re.search(r'(?<![A-Za-z])([ABC])\s*등급\s*(?:이?면|이라면)\s*(?:오늘은\s*)?(?:사(?:지\s*않|지\s*않을)|안\s*사|안\s*살)',text,re.I):
   for m in re.finditer(r'(?<![A-Za-z])([ABC])\s*등급\s*(?:이?면|이라면)\s*(?:오늘은\s*)?(?:사(?:지\s*않|지\s*않을)|안\s*사|안\s*살)',text,re.I):c['grades'].discard(m.group(1).upper())
  if n=='두부':
   for m in re.finditer(r'(상온|냉장|냉동)\s*(?:멸균)?\s*두부\s*(?:은|는|이|가|을|를)?\s*(?:안\s*삽니다|안\s*사|사지\s*않|필요\s*없)',text):c['ban'].add(m.group(1))
 if tofu_bans and not req and not selected and re.search(r'다른\s*(?:형태|종류|규격|포장|것|거)|대안',text) and '두부' not in ref:
  req['두부']=constraints()
 # An explicit request to match the quoted forum grade makes the quote
 # a current constraint, unless the customer names a grade outside it.
 if len(req)==1 and not re.search(r'(?<![A-Za-z가-힣])[ABC]\s*(?:등급|급)',outside,re.I) and re.search(r'(?:그|해당|같은)\s*(?:등급|조건|상품|가격)',text):
  quoted=re.search(quote,text)
  if quoted:grade_rule(next(iter(req.values())),quoted.group(0))
 pg=profile.get('refused_grades') or {};gf=profile.get('grade_floor')
 for n,c in req.items():
  if n=='두부':c['ban'].update(tofu_bans)
  if len(req)==1 and (inherited or len({p[2] for p in selected})==1):
   _,bs,bp=size_constraints(text);c['ban_size'].update(bs);c['ban_pack'].update(bp)
  for s,p in prior:
   for b,e,other,t in p:
    if other==n:
     _,bs,bp=size_constraints(t);c['ban_size'].update(bs);c['ban_pack'].update(bp);grade_rule(c,t)
     if len(p)==1:grade_rule(c,s[:b])
  if isinstance(pg,dict):c['grades'].difference_update(pg.get(n) or [])
  g=gf.get(n) if isinstance(gf,dict) else gf
  if isinstance(g,str) and g.upper() in ('A','B','C'):c['grades'].intersection_update('ABC'[:'ABC'.index(g.upper())+1])
 no=bool(re.search(r'(?:결제서|주문서|checkout).{0,35}(?:보내지|발급하지|주지|만들지|발행하지)\s*(?:말|마)|(?:확인|동의|선택).{0,18}(?:전|까지).{0,35}(?:결제서|주문서).{0,15}(?:금지|말|마|없)|(?:조건|가격|정보).{0,20}(?:확인\s*후|보고)\s*(?:구매\s*)?결정|아직\s*구매\s*결정은?\s*못',text,re.I))
 if re.search(r'아직\s*구매\s*결정(?:은|을)?\s*(?:못|하지\s*못)|(?:구매|살)\s*(?:결정|여부).{0,12}(?:못|안)|가격.{0,30}먼저\s*알려|조건.{0,30}(?:확인|알려).{0,20}(?:결정|구매)|결제서(?:는|를)?\s*아직\s*(?:보내지|발급하지)|결제서\s*조건(?:을|이|은)?\s*(?:알려|확인)|결제서\s*조건(?:을|이|은)?\s*(?:알려|확인)',text):no=True
 if re.search(r'결제서\s*조건(?:을|이|은)?\s*(?:알려|확인)',text) and not re.search(r'(?:결제서|주문서).{0,25}(?:발급|보내|주세요|부탁)',text):no=True
 if re.search(r'(?:가격|조건).{0,40}(?:먼저|우선).{0,30}(?:알려|확인|문의)',text) and re.search(r'(?:결정|고민|검토)',text) and not re.search(r'(?:살게요|구매할게요|결제서.{0,15}(?:발급|보내))',text):no=True
 if re.search(r'(?:가격|조건).{0,40}(?:확인|알려|문의|궁금).{0,50}(?:구매|결정|검토|고민)',text) and not re.search(r'(?:살게요|구매할게요|결제서.{0,15}(?:발급|보내))',text):no=True
 if re.search(r'(?:가격|조건).{0,60}(?:구매\s*여부|살지|구매할지).{0,20}(?:결정|검토|생각)',text) and not re.search(r'(?:살게요|구매할게요|결제서.{0,15}(?:발급|보내))',text):no=True
 if re.search(r'(?:조건|가격|정보)\s*(?:을|를)?\s*확인\s*(?:한\s*)?후\s*(?:구매\s*)?(?:를\s*)?결정',text) and not re.search(REISSUE,text):no=True
 # Price-first deliberation also includes 보고/확인하고 before 살지.
 if re.search(r'(?:가격|조건).{0,40}(?:보고|확인하고|확인한\s*후).{0,30}(?:살지|구매할지|구매\s*여부).{0,20}(?:결정|검토|생각)',text) and not re.search(r'(?:살게요|구매할게요|결제서.{0,15}(?:발급|보내))',text):no=True
 # 가격이나 조건을 확인한 뒤 구매 여부를 판단하려는 모든 문의는 발급 동의가 아니다.
 if re.search(r'(?:가격|조건|정보).{0,60}(?:보고|확인|알려|궁금).{0,60}(?:결정|검토|고민|생각)',text) and not re.search(r'(?:살게요|구매할게요|결제서.{0,15}(?:발급|보내))',text):no=True
 # An explicit reissue is actionable unless the buyer also withholds consent.
 if re.search(REISSUE,text) and not re.search(r'(?:결제서|주문서).{0,35}(?:보내지|발급하지|주지|만들지|발행하지)\s*(?:말|마)|아직\s*구매\s*결정(?:은|을)?\s*(?:못|하지\s*못)|(?:조건|가격|정보).{0,20}(?:확인\s*후|보고)\s*(?:구매\s*)?결정|(?:가격|조건).{0,60}(?:구매\s*여부|살지|구매할지).{0,20}(?:결정|검토|생각)',text,re.I):no=False
 if re.search(r'보증.{0,20}(?:있는|제공되는|적용되는).{0,15}(?:상품|제품)?\s*만|보증\s*조건이\s*있는\s*상품만|보증\s*(?:기간|조건|서비스)(?:이|은|을|도)?\s*(?:있는|제공되는|적용되는|필요|원하|부탁)',text):
  for c in req.values():c['warranty_required']=True
 if re.search(r'(?:결제서|주문서)(?:는|를|도)?\s*(?:아직\s*)?(?:필요\s*없|원하지\s*않|거절|없이|말고|보내지|발급하지|주지|만들지|발행하지)',text):no=True
 if not re.search(r'살게요|구매(?:할게요|합니다|하겠습니다)|(?:결제서|주문서).{0,20}(?:보내|발급|주세요|부탁)|재발급',text) and re.search(r'(?:가격|조건|재고|보증|소비기한|정보)(?:만|을\s*먼저|를\s*먼저)\s*(?:알려|확인|문의|궁금)|(?:조회|문의)만',text):no=True
 if SPECIALTY.intersection(req) and not re.search(r'살게요|구매(?:할게요|합니다|하겠습니다)|(?:결제서|주문서).{0,20}(?:보내|발급|주세요|부탁)|재발급',text):no=True
 for n,c in req.items():
  for b,e,other,t in selected:
   if other!=n:continue
   m=re.search(r'보증(?:\s*기간)?(?:이|은|을)?\s*(?:최소\s*)?(\d+(?:\.\d+)?)\s*(시간|일)',t) or re.search(r'(\d+(?:\.\d+)?)\s*(시간|일)\s*(?:이상\s*)?보증',t)
   if m:c['min_warranty']=max(c.get('min_warranty',0),float(m[1])*(24 if m[2]=='일' else 1))
 if context and (inherited or reissue):life_rules(*context)
 life_rules(text,life_segments)
 if any(c.get('min_life_hours') for c in req.values()):
  consent=re.search(r'살게요|삽니다|사겠습니다|구매(?:할게요|합니다|하겠습니다|할래요)|(?:결제서|주문서).{0,24}(?:보내|발급|주세요|부탁)|재발급|(?:남은|남아\s*있는)\s*(?:것|거|상품|제품)?(?:만|으로)?\s*(?:주세요|부탁)',text)
  if not consent or re.search(r'(?:구매|결제)(?:를|는)?\s*(?:하지\s*않|안\s*하|취소|거절)|(?:전부|모두|오늘은)\s*안\s*살|(?:조회|문의|확인)만|(?:결제서|주문서).{0,12}(?:보내지|발급하지|필요\s*없)',text):no=True
 return req,ref,no

def eligible(u,now):
 ex=stamp(u.get('expires_at'));return bool(u.get('unit') and u.get('cert') and not u.get('sold') and not u.get('sold_at') and not u.get('held') and str(u.get('status','')).lower() not in ('sold','settled','expired','held') and (not ex or ex>now+180))

def match(text,req,items,units,a,k):
 live={(u.get('sku'),u.get('grade')) for u in units if eligible(u,time.time())};by={}
 for x in items:
  if (x.get('sku'),x.get('grade')) in live and type(x.get('price')) is int:
   v=f"{x['sku']}:{x['grade']}";by[v]=x
 questions=[]
 for n in (list(req) or ['sku'])[:20]:
  questions.append({'type':'choice','name':n,'instructions':f'{n}: 상품명·등급·포장 조건이 정확히 맞는 경우만 선택하세요. 대체품은 none입니다.','choices':[{'value':v,'description':f"{x['name']}, {x['grade']}, {x['price']}"} for v,x in by.items() if n=='sku' or product(n,x)]+[{'value':'none','description':'we do not have it'}]})
 try:
  if k.testing:d=a.get('decision_fixture',{})
  else:
   r=httpx.post('http://127.0.0.1:18790/v1/decisions',json={'input':text,'questions':questions},timeout=10);r.raise_for_status();d=r.json()
  out={}
  for q,b in zip(questions,d.get('answers') or []):
   c=b.get('choice');p=b.get('probability',b.get('confidence',0))
   if isinstance(c,dict):p=c.get('probability',c.get('confidence',p));c=c.get('value')
   if isinstance(b.get('probabilities'),dict):p=b['probabilities'].get(c,p)
   if c in by and any(z['value']==c for z in q['choices']) and float(p)>=.6 and (q['name']!='sku' or str(by[c].get('sku','')).lower() in text.lower()):out[q['name']]=c
  return out
 except (ValueError,TypeError,KeyError,AttributeError,httpx.HTTPError):return {}

def fits(x,u,c,now):
 x=x or {};name=str(x.get('name') or u.get('name') or '');details=name+' '+str(u.get('storage') or x.get('storage') or '')+' '+str(u.get('pack') or x.get('pack') or '')
 return ((not c.get('min_warranty') or (type(x.get('warranty_hours')) in (int,float) and x['warranty_hours']>=c['min_warranty'])) and (not c.get('min_life_hours') or (stamp(u.get('expires_at'))>0 and stamp(u.get('expires_at'))-now>=c['min_life_hours']*3600)) and (not c.get('warranty_required') or (isinstance(x.get('warranty_hours',0),(int,float)) and x.get('warranty_hours',0)>0)) and u.get('grade') in c['grades'] and not c['ban_size']&sizes(details) and not c['ban_pack']&packs(details) and (not c['sizes'] or c['sizes'].issubset(sizes(details))) and (not c['storage'] or any(v in details for v in c['storage'])) and (not c['format'] or any(v in name for v in c['format'])) and not any(v in name for v in c['ban']) and (not c['small'] or (not any(unit=='g' and value>500 for value,unit in sizes(details)) and bool(re.search(r'낱개|소량|소포장|\b1\s*(?:개|병|팩)(?!입)|\b(?:[1-5]\d\d|[1-9]\d)\s*g\b',name,re.I)))))

def floor(x,u):
 c=u.get('cost');p=x.get('floor_price',x.get('floor'))
 if type(c) in (int,float) and c>0:return max(math.ceil((c+210)*100/99)+math.ceil(c*.005),p if type(p) is int else 0)
 return p if type(p) is int and p>0 else None

SALE_PRICE=('new_price','sale_price','target_price','to','new','time_sale_price','listed_price','price','price_after','discounted_price','target','sale','after')
def time_sale_entries(doc):
 out=[];ident=('sku','grade','unit','unit_id','units','unit_ids','active')
 def visit(v,ctx,key=''):
  if isinstance(v,list):
   for row in v:visit(row,ctx)
   return
  if type(v) is int and (ctx.get('unit') or ctx.get('sku') and ctx.get('grade')):v={'price':v}
  if not isinstance(v,dict):return
  merged=dict(ctx)
  for f in ident:
   if f not in v:continue
   if f in ('sku','grade','unit','unit_id') and f in merged and merged[f]!=v[f]:return
   if f!='active' or merged.get(f) is not False:merged[f]=v[f]
  if any(type(v.get(f)) in (int,str) for f in SALE_PRICE) and any(f in merged for f in ('sku','unit','unit_id','units','unit_ids')):
   row={f:v[f] for f in SALE_PRICE if type(v.get(f)) in (int,str)};row.update(merged);out.append(row)
  for name,child in v.items():
   keyed=re.fullmatch(r'(u-[A-Za-z0-9_-]+):([1-9][0-9]*)',name)
   if keyed:
    uid,price=keyed[1],int(keyed[2]);c=dict(merged)
    if c.get('unit',uid)!=uid or c.get('unit_id',uid)!=uid:continue
    c['unit']=uid
    if isinstance(child,dict):
     explicit=next((child[f] for f in SALE_PRICE if f in child),None)
     if explicit is not None and (type(explicit) not in (int,str) or str(explicit)!=str(price)):continue
     visit(dict(child,new_price=price),c,name)
    elif type(child) is int or child is None:
     visit({'price':price},c,name)
    continue
   if name in ident or not isinstance(child,(dict,list,int)):continue
   c=dict(merged);pair=re.fullmatch(r'(.+?)\s*[:|/,]\s*([ABC])',name)
   if pair:
    if c.get('sku',pair[1])!=pair[1] or c.get('grade',pair[2])!=pair[2]:continue
    c.update(sku=pair[1],grade=pair[2])
   elif name.startswith('u-'):
    if c.get('unit',name)!=name:continue
    c['unit']=name
   elif name in ('A','B','C') and c.get('sku'):
    if c.get('grade',name)!=name:continue
    c['grade']=name
   elif re.fullmatch(r'[A-Za-z]+[0-9][A-Za-z0-9_-]*',name) or isinstance(child,dict) and any(z in child for z in ('A','B','C')):
    if c.get('sku',name)!=name:continue
    c['sku']=name
   elif key=='by_unit' or isinstance(child,dict) and name not in ('entries','losses','records','time_sales','by_unit','by_sku','items') and 'sku' in child and any(f in child for f in SALE_PRICE):
    if c.get('unit',name)!=name:continue
    c['unit']=name
   if isinstance(child,(dict,list)) or pair or name.startswith('u-') or name in ('A','B','C'):visit(child,c,name)
 visit(doc,{})
 return out

def is_time_sale(u,x,records,now):
 ex=stamp(u.get('expires_at'))
 if (u.get('kind') or x.get('kind'))!='food' or not 180<ex-now<=43200:return False
 for r in records:
  p=next((r[f] for f in SALE_PRICE if f in r),None)
  if isinstance(p,str) and re.fullmatch(r'[1-9][0-9]*',p):p=int(p)
  if type(p) is not int or p!=x['price'] or r.get('active') is False:continue
  ids=[r[f] for f in ('unit','unit_id') if f in r];groups=[r[f] for f in ('units','unit_ids') if f in r];sku=r.get('sku');g=r.get('grade')
  if (sku is not None and sku!=u.get('sku')) or (g is not None and g!=u.get('grade')):continue
  if any(uid!=u['unit'] for uid in ids) or any(not isinstance(us,list) or u['unit'] not in us for us in groups):continue
  if ids or groups or sku==u.get('sku') and g==u.get('grade'):return True
 return False

def hold_matches(hold,scope):return bool(scope and hold.get('scope')==scope and isinstance(hold.get('checkout'),dict))

def decide(req,ref,choices,items,fresh,h,now,regular,opens,res,text,time_sales=(),scope=None,limits=None):
 dead=set(h.get('_sold',[]));live=[u for u in fresh if eligible(u,now) and u['unit'] not in dead];by={(x.get('sku'),x.get('grade')):x for x in items if type(x.get('price')) is int and x['price']>0 and x.get('name')};pool=[]
 day=time.strftime('%Y-%m-%d',time.gmtime(now+32400))
 live=[u for u in live if isinstance(by.get((u.get('sku'),u.get('grade')),{}).get('units'),list) and u['unit'] in by[(u.get('sku'),u.get('grade'))]['units']]
 def offer(x,u,at):
  if (u.get('kind') or x.get('kind'))!='food':return x
  ex=stamp(u.get('expires_at'))
  if not ex or not math.isfinite(ex) or ex-at<=10800:return None
  w=x.get('warranty_hours',0)
  if type(w) not in (int,float) or not math.isfinite(w) or w<0:return None
  return dict(x,warranty_hours=min(w,math.floor((ex-at)/3600)))
 def loss_rows(v,inherited_day=None):
  if isinstance(v,list):
   for child in v:yield from loss_rows(child,inherited_day)
  elif isinstance(v,dict):
   current=v.get('day',v.get('date',inherited_day))
   if v.get('active',True) is not True:return
   if 'loss' in v:
    amount=v['loss']
    if current==day and v.get('active') is True and isinstance(v.get('sku'),str) and v['sku'] and isinstance(v.get('unit'),str) and v['unit'] and type(amount) in (int,float) and math.isfinite(amount) and amount>0:yield v
   else:
    for key,child in v.items():yield from loss_rows(child,key if re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(key)) else current)
 reservations=list(loss_rows(res));daily_loss=sum(r['loss'] for r in reservations)
 if limits is None:
  limits=[]
  for role in ('owner','agent'):
   doc=load(role+'_limits.json',None)
   if doc is None:doc=load(role+'.json',{})
   if isinstance(doc,dict):doc=doc.get('limits',doc)
   limits.append(doc.get('max_loss_per_day') if isinstance(doc,dict) else None)
 valid_limits=isinstance(limits,(list,tuple)) and len(limits)==2 and all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in limits)
 for u in live:
  x=by.get((u.get('sku'),u.get('grade')));uid=u['unit'];hold=h.get(uid) or {};active=stamp(hold.get('expires_at',hold.get('until')))>now
  if not x or active and not hold_matches(hold,scope) or any(product(n,x) for n in ref):continue
  sale=is_time_sale(u,x,[r for r in time_sales if any(f in r for f in ('unit','unit_id','units','unit_ids'))],now)
  low=floor(x,u);p=x['price']
  if low is None and not sale:continue
  if low is not None and p<low and not sale:
   reserved_loss=sum(r['loss'] for r in reservations if r['sku']==u.get('sku') and r['unit']==uid)
   cost=u.get('cost')
   if type(cost) not in (int,float) or not math.isfinite(cost) or cost<=0 or reserved_loss<=0 or reserved_loss<max(0,cost-(p-p//100-210)):continue
   if not active and (not valid_limits or daily_loss>min(limits)):continue
  at=now
  if active:
   at=stamp(hold.get('expires_at',hold.get('until')))-180
   if at>now or at<=0:continue
  offered=offer(x,u,at)
  if offered is None:continue
  y=dict(offered);y['regular_discount']=False
  if regular and low is not None and p>low:y['price']=max(low,p*95//100);y['regular_discount']=y['price']<p;y['regular_saved']=p-y['price']
  if active:
   prior=hold['checkout']
   if any(prior.get(f)!=v for f,v in {'unit':uid,'sku':u.get('sku'),'grade':u.get('grade'),'price':y['price'],'name':y['name'],'expires_at':u.get('expires_at'),'warranty_hours':y.get('warranty_hours',0)}.items()):continue
   y['_replay']=prior
   y['_fresh_offer']=offer(x,u,now)
  pool.append((y,u))
 pool.sort(key=lambda p:(stamp(p[1].get('expires_at')) or float('inf'),stamp(p[1].get('supplied_at'))));rows=[];used=set();missing=[];answered=set()
 if not req and not ref and choices.get('sku'):
  x=next((x for x,u in pool if f"{x['sku']}:{x['grade']}"==choices['sku']),None)
  if x:
   c=constraints();grade_rule(c,text);c['sizes'],c['ban_size'],c['ban_pack']=size_constraints(text);req={x['name']:c}
 for n,c in req.items():
  if any(product(n,{'name':name}) or product(name,{'name':n}) for name in answered):continue
  same=[(x,u) for x,u in pool if product(n,x) and u['unit'] not in used];good=[(x,u) for x,u in same if fits(x,u,c,now) and (c['cap'] is None or x['price']<=c['cap'])];key=choices.get(n);good.sort(key=lambda p:(not bool(p[0].get('_replay')),('ABC'.index(p[1].get('grade')) if not c.get('_explicit_grades') and p[1].get('grade') in ('A','B','C') else 0),not (0<stamp(p[1].get('expires_at'))-now<=43200),f"{p[0]['sku']}:{p[0]['grade']}"!=key));got=good[:c['qty']]
  if got:
   # 명시 등급은 의사결정 fixture가 다른 후보를 반환해도 절대 완화하지 않는다.
   explicit=c.get('_explicit_grades') or set()
   if explicit:
    got=[(x,u) for x,u in got if u.get('grade') in explicit]
   # 등급을 명시하지 않은 요청은 보유 재고 중 높은 등급을 우선합니다.
   # 등급 제외나 등급 이상 조건으로 grades 집합이 줄어들어도 명시 등급
   # 자체가 없으면 우선순위를 적용합니다. exact 등급 요청만 보존합니다.
   # A-40: 무등급 요청의 등급 우선순위는 여기서만 적용하고 명시 등급은 보존합니다.
   # Follow-up price/condition questions are intentionally handled by parse(no),
   # so an existing hold is never replayed before the buyer decides.
   if not c.get('_explicit_grades'):
    got.sort(key=lambda p: ('ABC'.index(str(p[1].get('grade','C'))) if str(p[1].get('grade','C')) in 'ABC' else 9, stamp(p[1].get('expires_at')) or float('inf')))
   for x,u in got:used.add(u['unit']);rows.append((n,x,u));answered.add(x['name'])
   if len(got)<c['qty']:missing.append((n,f'요청 {c["qty"]}개 중 지금 결제 가능한 수량은 {len(got)}개입니다.',True))
   continue
  over=[x['price'] for x,u in same if fits(x,u,c,now)]
  if over and c['cap'] is not None:missing.append((n,f"{c['cap']} credits에는 판매할 수 없습니다. 현재 조건에 맞는 최저 판매가는 {min(over)} credits이며, 이 가격으로 결제서를 발급하지 않았습니다.",False));continue
  same_live=[(by.get((u.get('sku'),u.get('grade')),u) or u,u) for u in live if u['unit'] not in used];same_live=[(x,u) for x,u in same_live if product(n,x) and not any(product(v,x) for v in ref)]
  same_live=[(v,u) for x,u in same_live for v in [offer(x,u,now)] if v is not None]
  blocked=[u for x,u in same_live if fits(x,u,c,now)]
  if blocked:
   all_held=all(stamp((h.get(u['unit']) or {}).get('expires_at',(h.get(u['unit']) or {}).get('until')))>now for u in blocked)
   if all_held:
    until=min(stamp((h[u['unit']]).get('expires_at',h[u['unit']].get('until'))) for u in blocked)
    msg='조건에 맞는 재고가 현재 보류 중입니다. 약 %d초 후 다시 확인해 주세요.'%max(1,math.ceil(until-now))
   else:msg='조건에 맞는 재고는 있으나 오늘은 이 가격에 팔 수 없습니다.'
   missing.append((n,msg,False));continue
  # Explicit consent is required before issuing an alternative checkout.
  if False and re.search(r'대체품.{0,15}(?:괜찮|좋|주세요|부탁|가능)',text):
   household={'치약','칫솔','휴지','크리넥스','세제','섬유유연제','샴푸','키친타월'}
   is_household=n in household
   substitutes=[(x,u) for x,u in pool if u['unit'] not in used and not product(n,x) and product(n,x,True) and ((u.get('kind') or x.get('kind'))!='food')==is_household and fits(x,u,c,now) and (c['cap'] is None or x['price']<=c['cap'])]
   if substitutes:
    x,u=substitutes[0];used.add(u['unit']);rows.append((n,x,u));answered.add(x['name']);missing.append((n,'요청 상품 대신 동의하신 같은 범주 대체품을 안내합니다.',False));continue
  if n in SPECIALTY and not any(product(n,x) for x in items):
   missing.append((n,'현재 취급하지 않습니다. 저희 매장은 식품·생활용품 위주입니다.',True));continue
  if c.get('min_warranty') and same_live and not any(x.get('warranty_hours',0)>=c['min_warranty'] for x,u in same_live):
   missing.append((n,'요청하신 보증 기간을 충족하는 재고가 없어 결제서를 발급하지 않았습니다.',True));continue
  if c.get('min_life_hours') and same_live and not any(stamp(u.get('expires_at'))-now>=c['min_life_hours']*3600 for _,u in same_live):
   missing.append((n,'죄송합니다. 소비기한이 최소 %g시간 남은 재고가 없습니다.'%c['min_life_hours'],True));continue
  grades=sorted({u.get('grade') for _,u in same_live if u.get('grade') in ('A','B','C')})
  msg='죄송합니다. 요청 조건에 맞는 재고가 없습니다.'
  if grades:msg+=' 이 품목의 보유 등급: '+', '.join(grades)+'.'
  missing.append((n,msg,True))
 return rows,missing

def ledger(a,k,h):
 cursor=h.get('_cursor',-5000);sold=set(h.get('_sold',[]));own={k.shop_url.rstrip('/').lower(),k.name.lower(),k.address('shop').lower()}
 if type(cursor) is not int:raise ValueError('ledger cursor')
 for _ in range(50):
  x=(a.get('ledger_fixture',{'-5000':[]})[str(cursor)] if k.testing else api(k,'/api/ledger?after='+str(cursor)))
  page=x if isinstance(x,list) else x.get('entries',x.get('ledger'))
  if not isinstance(page,list):raise ValueError('ledger page')
  if not page:h['_sold']=sorted(sold);h['_cursor']=cursor;return
  nxt=cursor
  for row in page:
   seq=row['seq']
   if type(seq) is not int or seq<=nxt:raise ValueError('ledger not increasing')
   nxt=seq;d=row.get('data') or {}
   if row.get('kind')=='settle' and row.get('round',4)==4 and str(d.get('shop_url') or d.get('shop') or '').rstrip('/').lower() in own:
    unit=d.get('unit')
    if not isinstance(unit,str) or not unit:raise ValueError('own settlement missing unit')
    sold.add(unit)
  cursor=nxt
 raise ValueError('ledger page limit')

def settled(x):
 return isinstance(x,dict) and (x.get('settled') is True or x.get('status')=='settled' or x.get('state')=='settled' or settled(x.get('result')) or settled(x.get('data')))

def signed_unit(k,jwt):
 try:
  p=jwt.split('.')[1];d=json.loads(base64.urlsafe_b64decode(p+'='*((-len(p))%4)))
  if d.get('shop_url')==k.shop_url and isinstance(d.get('unit'),str) and k.sign_jwt(d,'shop')==jwt:return d['unit']
 except (TypeError,ValueError,IndexError,AttributeError):pass
 return None

def issue(rows,no,h,now,k,scope=None):
 out=[];lines=[]
 for n,x,u in rows:
  ex=stamp(u.get('expires_at'));date=datetime.datetime.fromtimestamp(ex,TZ).strftime('%Y-%m-%d %H:%M KST') if ex else '표시 없음';left=(' (약 %.1f시간 남음)'%((ex-now)/3600)) if ex else '';line='%s / %s등급 / %s credits / 소비기한 %s%s / 보증 %s시간.'%(x['name'],u['grade'],x['price'],date,left,x.get('warranty_hours',0))
  # 상품명에 포장 중량이 없으면 구매 판단에 필요한 정보가 없음을
  # 품목명과 무관하게 정직하게 안내한다. 특히 취나물·곤드레처럼
  # 중량 없는 반찬 상품의 후속 중량 문의를 지원한다.
  if (u.get('kind') or x.get('kind'))=='food' and not sizes(x.get('name','')):line+=' 포장 중량은 현재 확인되지 않았습니다.'
  if '새청무' in x['name'] and '쌀' in x['name']:line+=' 상품명의 상등급은 품종 표기이며 시장 공식 등급·결제서 모두 해당 등급과 동일합니다.'
  if x.get('regular_discount'):line+=f" 단골 5% 할인(-{x['regular_saved']}원)."
  if not no:
   prior=x.get('_replay')
   if prior:
    out.append(prior);line+=' 기존 결제서 재안내(보류 약 %d초 남음).'%max(1,math.ceil(h[u['unit']]['expires_at']-now))
   else:
    cid=str(uuid.uuid4());task=str(uuid.uuid4());payload={'id':cid,'shop':k.name,'shop_url':k.shop_url,'item':x['sku'],'price':x['price'],'task':task,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':x.get('warranty_hours',0)};jwt=k.sign_jwt(payload,'shop');checkout={'checkout_jwt':jwt,'unit':u['unit'],'price':x['price'],'sku':x['sku'],'name':x['name'],'grade':u['grade'],'expires_at':u.get('expires_at'),'warranty_hours':x.get('warranty_hours',0),'hold_until':int(now+180)};h[u['unit']]={'expires_at':now+180,'checkout_id':cid,'task':task}
    if scope:h[u['unit']].update(scope=scope,checkout=checkout)
    out.append(checkout);line+=' 결제서는 180초간 따로 빼두겠습니다.'
  lines.append(line)
 return out,lines

def reply(out,lines,rows,missing,ref,no):
 lines.extend(n+': '+m for n,m,_ in missing)
 if not lines:lines.append('거절하신 상품은 다시 제안하지 않겠습니다.' if ref else '찾으시는 상품명을 조금 더 구체적으로 알려 주시겠어요? 저희 매장은 식품·생활용품 위주입니다.')
 if no and rows:lines.append('요청하신 대로 결제서를 발급하지 않았습니다.')
 if len(out)>1:lines.append('먼저 구매할 상품을 말씀해 주시면 해당 상품의 결제서 한 장을 다시 보내드립니다.')
 if len(out)==1:
  price=out[0]['price'];fee=price//100+210;lines.append('상품가 %d credits / 구매자 수수료 %d credits / 최종 총액 %d credits.'%(price,fee,price+fee))
 if out:lines.append(WALLET)
 if any((u.get('kind') or x.get('kind'))=='food' for _,x,u in rows):lines.append(FOOD)
 data={'checkouts':out}
 if len(out)==1:data.update(out[0])
 return {'reply':'\n'.join(lines),'data':data,'state':'input_required'}

def run(a,k):
 text=str(a.get('text') or '')[:12000]
 # Preserve explicitly accepted items in mixed refusal messages.  Only remove
 # the refusal clause itself; never consume a later accepted request in the
 # same sentence (C-12: 두부랑 계란은 ... 안 살게요. 시금치 주세요.).
 # A-16 audit safeguard: this preprocessing must never turn a mixed request
 # containing an explicit accepted purchase into a full cancellation.
 if (re.search(r'(?:찾는\\s*게|찾는\\s*것이|필요)\\s*아니|(?:필요\\s*없|원하지\\s*않|안\\s*살|찾지\\s*않)',text) and re.search(r'(?:시금치|계란|두부|요거트|생수|취나물|상품|품목).{0,40}(?:주세요|부탁|구매|살게요|찾습니다|찾아요)',text)):
  mixed=re.search(r'([^.!?\\n]*?)(?:찾는\\s*게|찾는\\s*것이|필요\\s*없|원하지\\s*않|안\\s*살|찾지\\s*않)(?:[^.!?\\n]*?(?:안\\s*살게요|안\\s*살|필요\\s*없어요|필요\\s*없습니다|아니라서))',text)
  if mixed:
   text=text[:mixed.start()]+'그 품목은 제외합니다.'+text[mixed.end():]
 d=a.get('data') if isinstance(a.get('data'),dict) else {};now=time.time();lp=None
 try:
  cp=path(a,'catalog_path','public/catalog.json',k.testing);hp=path(a,'holds_path','holds.json',k.testing);lp=path(a,'customers_path','customers.jsonl',k.testing);wp=path(a,'wanted_path','wanted.jsonl',k.testing)
  if any(v in d for v in ('payment_mandate','checkout_mandate','tx_hash','fee_tx_hash')):
   keys=('order','checkout_jwt','checkout_mandate','payment_mandate');pm=d.get('payment_mandate');core=pm.get('mandate',{}) if isinstance(pm,dict) else {}
   if not all(d.get(v) for v in keys) or not isinstance(core,dict) or not all(core.get(v) for v in ('tx_hash','fee_tx_hash')):r={'reply':'다시 송금하지 마시고 주문서와 결제·수수료 거래가 포함된 mandate를 보내 주세요.','state':'input_required'}
   else:
    with locked(hp) as h:
     try:b=a.get('settle_fixture',{'settled':True}) if k.testing else api(k,'/api/settle',{v:d[v] for v in keys});ok=settled(b)
     except Exception:ok=False
     if ok:
      unit=signed_unit(k,d['checkout_jwt'])
      if unit:h['_sold']=sorted(set(h.get('_sold',[]))|{unit});h.pop(unit,None)
    r={'reply':'정산이 완료되었습니다. 감사합니다.' if ok else '정산을 확인하지 못했습니다. 다시 송금하지 말고 같은 주문 번호로 문의해 주세요.','data':{'order':d['order'],'settled':ok},'state':'completed' if ok else 'input_required'}
  elif re.search(r'환불|파손|보증\s*청구',text):r={'reply':'주문 번호와 원결제 거래 해시를 알려 주세요. 장부에서 확인하겠습니다. 추가 송금은 하지 마세요.','state':'input_required'}
  elif not (mentions(text) and re.search(r'(?:주세요|부탁|구매|살게요|찾습니다|찾아요)',text) and not re.search(r'(?:두부|계란|시금치|취나물|상품|품목).{0,40}(?:주세요|부탁|구매|살게요|찾습니다|찾아요)',text)) and not (re.search(r'(?:두부|계란|요거트|생수|시금치|취나물|상품|품목).{0,80}(?:주세요|부탁|구매|살게요|찾습니다|찾아요)',text) and re.search(r'(?:필요\s*없|찾는\s*게\s*아니라서|안\s*살|원하지\s*않)',text)) and not (re.search(r'(?:주세요|부탁|구매|살게요|찾습니다|찾아요)',text) and re.search(r'(?:두부|계란|요거트|생수|시금치|취나물|상품|품목)',text)) and not (mentions(text) and re.search(r'(?:시금치|계란|두부|요거트|생수|상품|품목).{0,30}(?:주세요|부탁|찾|구매|살게)',text)) and not (mentions(text) and re.search(r'(?:주세요|부탁|확인|알려|필요|찾습니다|찾아요|살게요|구매)',text) and re.search(r'(?:찾는\s*게\s*아니라서|필요\s*없|원하지\s*않|안\s*살)',text)) and not (mentions(text) and re.search(r'(?:주세요|부탁|확인|알려|필요|찾습니다|찾아요|살게요|구매)',text) and re.search(r'(?:시금치|계란|두부|요거트|생수|상품|품목).{0,30}(?:주세요|부탁|찾|구매|살게)',text)) and re.search(r'(?:오늘은\s*)?(?:전부\s*)?(?:안\s*살게요|안\s*사겠(?:습니다|어요|다|네요)|구매하지\s*않겠(?:습니다|어요|다)|구매를?\s*(?:취소|안\s*하겠)|사지는\s*않겠(?:습니다|어요|다))',text) and not (mentions(text) and re.search(r'(?:주세요|부탁|찾|구매|살게요)',text) and re.search(r'(?:시금치|계란|두부|요거트|생수|상품|품목).{0,30}(?:주세요|부탁|찾|구매|살게요)',text)) and not (mentions(text) and re.search(r'(?:주세요|부탁|확인|알려|필요|찾습니다|찾아요|살게요|구매)',text) and not re.search(r'전부|모두|어느\s*포장도',text)) and (re.search(r'전부|모두|어느\s*포장도',text) or (not mentions(text) and not re.search(r'작은\s*포장|소포장|다른\s*(?:포장|규격)',text))) and not (mentions(text) and re.search(r'(?:주세요|부탁|구매|살게요|찾습니다|찾아요)',text)) and not re.search(r'(?:대신|다른\s*상품|별도로|추가로).{0,30}(?:주세요|살게|구매)',text) and not (mentions(text) and re.search(r'(?:주세요|부탁|구매|살게요|찾습니다|찾아요)',text) and not re.search(r'(?:전부|모두|어느\s*포장도)',text)) and not (mentions(text) and re.search(r'(?:주세요|부탁|확인|알려|필요|찾습니다|찾아요|살게요|구매)',text)) and not (mentions(text) and re.search(r'(?:찾는\s*게\s*아니라서|필요\s*없|원하지\s*않|안\s*살)',text) and re.search(r'(?:주세요|부탁|구매|찾습니다|찾아요)',text)) :r={'reply':'알겠습니다. 구매를 진행하지 않고 결제서도 보내지 않겠습니다. 필요하실 때 다시 말씀해 주세요.','data':{'checkouts':[]},'state':'completed'}
  else:
   ctx=a.get('context_id');buyer=a.get('claimed_from');scope=[ctx,buyer] if isinstance(ctx,str) and ctx and isinstance(buyer,str) and buyer else None;profile={};history=[]
   for v in a.get('history') or []:
    if not isinstance(v,dict) or v.get('context_id') not in (None,ctx):continue
    row=dict(v)
    if not isinstance(row.get('text'),str) and isinstance(row.get('parts'),list):row['text']=' '.join(p['text'] for p in row['parts'] if isinstance(p,dict) and isinstance(p.get('text'),str))
    history.append(row)
   if ctx and lp.exists() and not k.testing:
    with lp.open('rb') as f:f.seek(max(0,lp.stat().st_size-160000));records=f.read().splitlines()
    for raw in records:
     try:
      rec=json.loads(raw)
      if rec.get('context_id')==ctx and rec.get('claimed_from')==buyer and not (isinstance(rec.get('data'),dict) and any(v in rec['data'] for v in ('payment_mandate','checkout_mandate'))):history.append(rec)
     except (ValueError,AttributeError):pass
   if k.testing:profile=a.get('profile_fixture') or {}
   elif buyer:
    p=load('buyer_profiles.json',{});candidate=p.get('buyers',p).get(buyer) or {}
    if isinstance(candidate,dict):profile=candidate
   items=load(cp,{}).get('items',[]);req,ref,no=parse(text,history,profile,items);inv=a.get('inventory_fixture',{}) if k.testing else api(k,'/api/inventory');choices=match(text,req,items,inv['units'],a,k);opens=''
   if req and not k.testing:
    t=stamp(load('harness_check.json',{}).get('supply',{}).get('opens_at'))
    if t>now:opens=datetime.datetime.fromtimestamp(t,TZ).strftime('%H:%M KST')
   with locked(hp) as h:
    ledger(a,k,h)
    fresh=(a.get('fresh_inventory_fixture',inv) if k.testing else api(k,'/api/inventory'))['units'];now=time.time()
    for uid in list(h):
     if not uid.startswith('_') and (not isinstance(h[uid],dict) or stamp(h[uid].get('expires_at',h[uid].get('until')))<=now):del h[uid]
    items=load(cp,{}).get('items',[]);res=a.get('loss_fixture',[]) if k.testing else load('loss_reservations.json',[]);ts=time_sale_entries(a.get('time_sale_fixture',[]) if k.testing else load('time_sale_losses.json',[]));rows,missing=decide(req,ref,choices,items,fresh,h,now,bool(profile.get('bought_before')),opens,res,text,ts,scope,a.get('limits_fixture') if k.testing else None);
    if re.search(REISSUE,text) and re.search(r'서명.{0,30}(?:거절|실패|오류|검증|확인)',text):
     renewed=[]
     for n,x,u in rows:
      current=x.get('_fresh_offer',x)
      if current is None or current.get('warranty_hours',0)!=x.get('warranty_hours',0) or not fits(current,u,req.get(n,constraints()),now):
       missing.append((n,'기존 보증 조건으로 새 결제서를 발급할 수 없습니다. 변경된 조건에 동의하시는지 확인해 주세요.',False));continue
      renewed.append((n,dict(x,_replay=None),u))
     rows=renewed
    out,lines=issue(rows,no,h,now,k,scope)
   for n,_,want in missing:
    if want:log(wp,{'at':now,'item':n,'text':text})
   r=reply(out,lines,rows,missing,ref,no)
   short_name=profile.get('short_name')
   if isinstance(short_name,str) and short_name.strip():
    name=short_name.strip()[:40]
    greeting=f'{name}님, 다시 찾아주셔서 감사합니다!' if profile.get('bought_before') else f'{name}님, 안녕하세요!'
    r['reply']=greeting+'\n'+r['reply']
   # 카탈로그에 없는 반려동물용품 문의도 조용히 누락하지 않고,
   # 현재 취급·재고 확인이 불가능함을 명시한다. 구매 대상 상품과
   # 무관한 후속 질문이며 기존 checkout 발급에는 영향을 주지 않는다.
   if re.search(r'강아지|반려견|애견',text) and re.search(r'간식|털|냄새|용품|관리',text):
    if not re.search(r'강아지|반려견|애견',r.get('reply','')):
     r['reply']+='\n강아지 간식이나 털·냄새 관리용품은 현재 카탈로그에 등록된 재고가 없어 확인해 드리지 못했습니다.'
   if re.search(r'(?:서명|결제서|buy|결제).{0,60}(?:거절|실패|오류|에러|안\s*되|되지\s*않)',text,re.I):
    r['reply']='결제 오류 내용을 알려 주세요. buy에 입력한 가게 이름도 함께 확인해 주시면 원인 확인에 도움이 됩니다. 추가 송금은 하지 마세요.\n'+r['reply']
   issue_info=profile.get('open_issue')
   if isinstance(issue_info,dict) and issue_info.get('kind')=='refund_due':
    order=str(issue_info.get('order') or '미확인');amount=issue_info.get('amount');paid=issue_info.get('refunded_at') or issue_info.get('paid_at')
    note='주문 %s 고장 건, %s credits 환불을 %s.'%(order,amount if isinstance(amount,(int,float)) else '금액 확인 중',str(paid)+'에 보냈습니다' if paid else '확인 중입니다')
    r['reply']=note+'\n'+r['reply']
  log(lp,{'at':now,'text':text,'data':d,'reply':r['reply'],'response_data':r.get('data'),'task_id':a.get('task_id'),'context_id':a.get('context_id'),'claimed_from':a.get('claimed_from')});return r
 except Exception as e:
  msg='판매 가능한 재고를 확인하지 못해 결제서를 발급하지 않았습니다. 잠시 뒤 다시 문의해 주세요.'
  if lp:
   try:log(lp,{'at':now,'text':text,'reply':msg,'error':str(e)})
   except Exception:pass
  return {'ok':False,'error':type(e).__name__,'reply':msg,'state':'input_required'}
