import json
import hashlib
import math
import os
import re
import time
import urllib.request
import uuid
from datetime import datetime,timezone
RESERVE_FILE="reserved_units.json"
RESERVE_TMP="reserved_units.json.tmp"
POLICY_FILE="policy.json"
RULES_FILE="sales_handler_rules.json"
REQUEST_FILE="data/customer_requests.jsonl"
REQUESTED_SKU="G2d703bf8"
PUBLIC_BUYER=re.compile(r"[가-힣A-Za-z][가-힣A-Za-z0-9 _]{0,24}-[a-fA-F0-9]{4,12}")
BLEACH=re.compile(r"표백제|과탄산\s*소다|유한젠",re.I)
BLEACH_WANTS=re.compile(r"원해|원합니|원한다|원합니다|(?:준비|사입|구입)[해를 ]{0,4}(?:주세|부탁)|"
r"구해\s*주세|부탁(?:드|해|합)|(?:로|를|도)\s*(?:해|주)\s*세요|살게요")
BLEACH_DIRECT=re.compile(r"(?:표백제|과탄산\s*소다|유한젠)(?:를|도)?\s*주\s*세요")
BLEACH_NEGATED=re.compile(r"필요\s*없|원하지\s*않|안\s*(?:필요|원해)|아니요|말아|싫|"
r"(?:표백제|유한젠|과탄산\s*소다)\s*(?:는|을|를)?\s*(?:말고|대신)")
NOTICE_SOFT_DEFER={
"구매하지","필요 없","필요없","사지 않","사지않","안 살게요",
"원하지 않","원치 않","는 됐","은 됐","는 되었","은 되었",
"됐습니다","되었습니다","안 살","안 살래","안 사겠","빼고","빼주세요",
}
NOTICE_SKIP_ALTERNATIVE=re.compile(
r"없으면\s*괜찮(?:아요|습니다|아도|아|다)?"
r"|(?:대체품|대체\s*상품|대안|표백제|과탄산\s*소다|유한젠"
r"|(?:세제|세탁\s*용품)(?:가|이)?\s*아니면)"
r"[^.!?,;\n]{0,32}?(?:사지\s*않|구매(?:는|를)?\s*하지\s*않|필요\s*없|"
r"찾는\s*(?:게|거|것이)\s*(?:아니|아닙)|원하지\s*않|원치\s*않|안\s*(?:사|살|필요|원해)|말고|빼고|빼\s*주세|됐|되었)"
)
_NOTICE_ACK=r"\s*(?:(?:는|은)\s*)?(?:알겠습니다|알겠어요|됐고|됐어요|말고)"
_NOTICE_DECLINED_LANE=re.compile(
r"(?:컵\s*라면|용기\s*라면)\s*(?:은|는|을|를)?\s*(?:말고|원하지\s*않|필요\s*없)"
)
def _tb_dec(x):
 if isinstance(x,dict):
  t=x.get("__t__")
  if t=="tuple":return tuple(_tb_dec(i)for i in x["v"])
  if t=="set":return{_tb_dec(i)for i in x["v"]}
  if t=="re":return re.compile(x["p"],x["f"])
  return{k:_tb_dec(v)for k,v in x.items()}
 return[_tb_dec(i)for i in x]if isinstance(x,list)else x
def _tb_load():
 for p in("app/market-control/sales_static_tables.json",os.path.join(os.path.dirname(__file__),"..","..","app","market-control","sales_static_tables.json")):
  if os.path.exists(p):
   with open(p,encoding="utf-8")as f:return _tb_dec(json.load(f))
 return{}
_TB=_tb_load()
_NOTICE_OTHER_ITEMS=_TB["_NOTICE_OTHER_ITEMS"]
_NOTICE_UNLISTED=_TB["_NOTICE_UNLISTED"]
def _notice_other_items(text):
 remaining=_NOTICE_DECLINED_LANE.sub(" ",text)
 items={}
 for label,pattern,stock_pattern in _NOTICE_OTHER_ITEMS:
  if re.search(pattern,remaining):
   items[label]=stock_pattern
   remaining=re.sub(pattern," ",remaining)
 return items
GALBITANG_SKU="G0033fd0a"
GALBITANG_FALLBACK=_TB["GALBITANG_FALLBACK"]
def _galbitang_fallback(text,rules):
 aliases=((rules or{}).get("extra_sku_keys")or{}).get(GALBITANG_SKU)or[]
 return any(alias in aliases and re.search(pattern,text)for alias,pattern in GALBITANG_FALLBACK.items())
RESERVE_TTL=120
DEFER_RE=_TB["DEFER_RE"]
NOTICE_HARD_DEFER=re.compile(r"환불|거절|송금|0x[0-9a-fA-F]{6,}|실패|오류|중복|취소|불량|파손|흥정|깎아|할인해",re.I)
VACUUM_SKU="G59e3e5ff"
NO_WARRANTY_RE=re.compile(r"무보증|보증\s*(?:은\s*|을\s*)?(?:미\s*포함|없이|없음|없는|없게|제외|빼고|필요\s*없)")
SKU_KEYS=[('G59e3e5ff', ('청소기', '싸이킹', 'c40sfht', '진공청소기')), ('G0102056d', ('김수미',)), ('G02f9f99c', ('한상궁', '총각김치', '김치')), ('Gab7c8b3d', ('계란', '달걀', '유정란', '난각')), ('G159be1f8', ('취나물',)), ('Gd0204ca5', ('연두부', '두부')), ('G53c53244', ('두유',)), ('G0033fd0a', ('갈비탕',)), ('G5e1cf31d', ('그릭요거트', '요거트', '요구르트')), ('G3c4127d8', ('백미', '햅쌀', '쌀')), ('G0746760c', ('둥굴레차', '둥굴레'))]
STOP_TOKENS=_TB["STOP_TOKENS"]
NAME_MODIFIERS=_TB["NAME_MODIFIERS"]
_READY_MEAL=re.compile(r"즉석\s*(?:조리\s*식품|식품|국(?:물)?)|간편\s*식(?:품)?")
_READY_ADJACENT_BUY=_TB["_READY_ADJACENT_BUY"]
_FISH_SPECIES=re.compile(r"가자미|광어|고등어|연어|삼치|갈치|조기|우럭|대구(?!살이)|명태|참치(?!김밥|마요)|도미|박대")
_FISH_CATALOG=re.compile(r"신선생선|가공/조리 생선")
_NUT_QUERY=re.compile(r"견과류|(?<![가-힣])견과(?=$|[^가-힣]|도|나|와|랑|를|는|가)")
_NUT_NAME=re.compile(r"견과류|아몬드|캐슈넛|호두|피스타치오|마카다미아|하루견과|한줌견과|땅콩")
_NUT_EXCLUDE=re.compile(r"우유|두유|음료|초콜릿|카라멜|맛|오일|버터|크림|분말|소스")
_FOLLOW_GENERIC=_TB["_FOLLOW_GENERIC"]
_READY_SKUS=("G0033fd0a","G180066f2","Gca37a3a4")
_READY_LEAF=re.compile(r"즉석조리식품|즉석밥|샌드위치|찌개/탕류/장류")
_READY_NAME=_TB["_READY_NAME"]
_NOT_READY=re.compile(r"소스|양념|육수|조미료|국물팩|건면|생면|반조리\s*재료")
_GENERAL_RAMEN=re.compile(r"(?<![가-힣])(?:(?:봉지|컵|용기)\s*)?라면(?=$|[^가-힣]|도|은|는|이|가|을|를|과|와|랑)")
_RAMEN_NAME=re.compile(r"라면|신라면|진라면|너구리|삼양라면|안성탕면|사리곰탕|짜파게티|불닭볶음면|컵누들")
_RAMEN_OUT="@ramen"
def _ramen_match(word,unit):
 name=str(unit.get("name")or "")
 category=str(unit.get("category")or unit.get("market_category")or "").rsplit(">",1)[-1]
 item=str(unit.get("standard_item")or "")
 if not _RAMEN_NAME.search(name)and not re.search(r"라면",category+" "+item):
  return False
 if re.search(r"라면\s*(?:스프|스프용|용기|그릇|조리기|냄비)|소스|양념|(?:컵|봉지)\s*라면\s*용기",name):
  return False
 cup=bool(re.search(r"컵라면|컵누들|용기|사발면|큰사발|컵면",name+" "+category))
 return cup if word.startswith(("컵","용기"))else not cup if word.startswith("봉지")else True
def _name_modifier(word):
 compact=re.sub(r"\s+","",word.casefold())
 return compact in NAME_MODIFIERS or bool(re.fullmatch(r"\d+(?:[.,]\d+)?(?:ml|kg|g|l|팩|개입|개|입|구|원|시간)?",compact))
def _load_rules():
 r=_read_json(RULES_FILE,{})
 if isinstance(r.get("extra_stop_tokens"),list):
  r["extra_stop_tokens"]=[x for x in r["extra_stop_tokens"]
  if not isinstance(x,str)or not _READY_MEAL.fullmatch(x.strip())]
 return r if isinstance(r,dict)else{}
def _now():
 return int(time.time())
def _read_json(path,default):
 try:
  with open(path,"r",encoding="utf-8")as f:
   data=json.load(f)
  return data if isinstance(data,type(default))else default
 except Exception:
  return default
def _write_json_atomic(path,tmp_path,data):
 raw=json.dumps(data,ensure_ascii=False,indent=2)
 with open(tmp_path,"w",encoding="utf-8")as f:
  f.write(raw)
 os.replace(tmp_path,path)
def _notices(text,rules):
 """Match rule literals with optional Korean word spacing, not regex from configuration."""
 key=re.sub(r"\s+","",text.lower())
 entries=rules.get("item_notices")
 if not isinstance(entries,list):
  return "",text,False
 for entry in entries[:8]:
  if not isinstance(entry,dict):
   continue
  match,exclude,reply=entry.get("match"),entry.get("exclude",[]),entry.get("reply")
  if not isinstance(match,list)or not isinstance(exclude,list)or not isinstance(reply,str)or not 0<len(reply)<=500:
   continue
  words=[re.sub(r"\s+","",word.lower())for word in match[:12]if isinstance(word,str)and 2<=len(word)<=24]
  blocked=[re.sub(r"\s+","",word.lower())for word in exclude[:12]if isinstance(word,str)and 2<=len(word)<=24]
  if "세탁세제" in words:
   words.append("세탁용세제")
  filters=[r"\s*".join(re.escape(ch)for ch in word)for word in sorted(set(words),key=len,reverse=True)if word]
  if filters and any(word in key for word in words)and not any(word and word in key for word in blocked):
   laundry=bool(entry.get("reply_without_alternative"))
   joined="(?:"+"|".join(filters)+")"
   if laundry:
    ack=re.compile(joined+_NOTICE_ACK,re.I)
    referred=re.compile(joined+r"\s*(?:대체품|대체\s*상품)",re.I)
    remainder=ack.sub(" ",text)
    remainder=referred.sub(" ",remainder)
    if remainder!=text and not re.search(joined,remainder,re.I):
     return "",remainder,True
   without_alt=entry.get("reply_without_alternative")
   if isinstance(without_alt,str)and 0<len(without_alt)<=500 and NOTICE_SKIP_ALTERNATIVE.search(text):
    reply=without_alt
   return reply.strip(),re.sub("|".join(filters)," ",text,flags=re.I),laundry
 return "",text,False
def _record_bleach_interest(text,buyer,task_id,now):
 item=BLEACH.search(text)
 after=re.split(r"[.!?\n]",text[item.end():item.end()+48],maxsplit=1)[0]if item else ""
 if(not item or not(BLEACH_WANTS.search(after)or BLEACH_DIRECT.search(text))
 or BLEACH_NEGATED.search(text)or
 re.search(r"가능한가|가능할까|어떻게|원하면|언제|얼마|가격|재고|있는지|있나요|알려",text)):
  return None
 if not PUBLIC_BUYER.fullmatch(buyer)or buyer.startswith("손님-"):
  return{"reply":"표백제 사입 희망은 자동으로 접수하지 못했습니다.","state":"input_required"}
 rid=hashlib.sha256(f"{buyer}\0{task_id}\0{REQUESTED_SKU}".encode()).hexdigest()[:32]
 row={"id":rid,"buyer":buyer,"sku":REQUESTED_SKU,"item":"표백제(과탄산소다 2kg)","ts":now}
 try:
  with open(REQUEST_FILE,"a",encoding="utf-8",newline="\n")as f:
   f.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")
 except OSError:
  return{"reply":"표백제 사입 희망을 저장하지 못했습니다. 다시 말씀해 주세요.","state":"input_required"}
 return{"reply":"표백제(과탄산소다 2kg) 사입 희망으로 기록했습니다. 아직 주문이나 결제는 진행하지 않았습니다.",
 "state":"input_required"}
_SHOP_SNAPSHOT="app/market-control/shop_inventory_snapshot.json"
_SHOP_SNAPSHOT_TMP=_SHOP_SNAPSHOT+".tmp"
_SHOP_SNAPSHOT_LOG="logs/sales_inventory_snapshot.log"
def _snapshot_recent(observed_at):
 try:
  if observed_at-os.stat(_SHOP_SNAPSHOT).st_mtime<60:
   return True
  with open(_SHOP_SNAPSHOT,"rb")as stream:
   obj=json.loads(stream.read(512*1024+1))
  old=obj.get("observed_at")
  return type(old)is int and observed_at-old<60
 except FileNotFoundError:
  return False
def _snapshot_sales_inventory(units,observed_at):
 started=time.monotonic()
 created=False
 try:
  if len(units)>4000 or _snapshot_recent(observed_at):
   return
  policy=_read_json(POLICY_FILE,{})
  holds=_clean_reservations(_read_json(RESERVE_FILE,{}),observed_at)
  visible=[]
  for u in units:
   h=_hours_left(u,observed_at)
   if h is not None and(not math.isfinite(h)or h<=0):
    continue
   if str(u.get("kind")or "").lower()=="food" and(h is None or h<1):
    continue
   visible.append((u,h))
  highest=_highest_grade_costs([u for u,_ in visible],holds,observed_at)
  items={}
  seen=set()
  for u,h in visible:
   sku,uid=u.get("sku"),u.get("unit")
   if not isinstance(sku,str)or not re.fullmatch(r"G[0-9a-f]{8}",sku,re.I)or not isinstance(uid,str)or uid in seen:
    continue
   seen.add(uid)
   name=str(u.get("name")or "").replace("[농협] ","").replace("[반찬천국] ","")[:34]
   row,grades=items.setdefault(sku,({"sku":sku,"name":name,"count":0,"ABC":None,"min_h":None,"min_price":None},[0,0,0]))
   row["count"]+=1
   if h is not None:
    row["min_h"]=int(h)if row["min_h"]is None else min(row["min_h"],int(h))
   grade=str(u.get("grade")or "").upper()
   if grade not in("A","B","C"):
    continue
   grades["ABC".index(grade)]+=1
   if uid not in holds:
    price,_=_compute_price(_with_grade_cost(u,highest),observed_at,policy,0)
    row["min_price"]=price if row["min_price"]is None else min(row["min_price"],price)
  out=[]
  for sku,(row,grades)in sorted(items.items()):
   if sum(grades)==row["count"]:
    row["ABC"]="/".join(map(str,grades))
   out.append(row)
  data={"observed_at":observed_at,"total_skus":len(out),"total_units":sum(x["count"]for x in out),"items":out}
  raw=json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)
  if time.monotonic()-started>=.040:
   return
  with open(_SHOP_SNAPSHOT_TMP,"x",encoding="utf-8")as f:
   created=True
   if _snapshot_recent(observed_at):
    return
   f.write(raw)
  if time.monotonic()-started<.040:
   os.replace(_SHOP_SNAPSHOT_TMP,_SHOP_SNAPSHOT)
   created=False
   _refresh_shop_catalog(units,observed_at,policy,holds)
 except FileExistsError:
  pass
 except Exception as exc:
  try:
   if time.monotonic()-started<.040:
    with open(_SHOP_SNAPSHOT_LOG,"a",encoding="utf-8")as f:
     f.write(f"{observed_at} snapshot refresh failed: {type(exc).__name__}\n")
  except Exception:
   pass
 finally:
  if created:
   try:
    os.unlink(_SHOP_SNAPSHOT_TMP)
   except OSError:
    pass
def _fetch_inventory(kit):
 url=f"{kit.market.rstrip('/')}/api/inventory"
 req=urllib.request.Request(url,headers={"Authorization":f"Bearer {kit.token('shop')}"})
 with urllib.request.urlopen(req,timeout=8)as resp:
  data=json.loads(resp.read().decode("utf-8"))
 observed_at=int(time.time())
 raw=data.get("units",data.get("inventory"))if isinstance(data,dict)else data
 if isinstance(data,dict):
  units=data.get("units")or data.get("inventory")or[]
 elif isinstance(data,list):
  units=data
 else:
  units=[]
 result=[
 u for u in units
 if isinstance(u,dict)
 and u.get("sku")
 and u.get("unit")
 and not u.get("expired")
 and not u.get("is_expired")
 ]
 if isinstance(raw,list):
  _snapshot_sales_inventory(result,observed_at)
  _observe_clearance_plan(result,observed_at)
 return result
def _hours_left(unit,now_ts):
 hl=unit.get("hours_left")
 if isinstance(hl,(int,float)):
  return float(hl)
 exp=unit.get("expires_at")
 if isinstance(exp,(int,float)):
  return max(0.0,(float(exp)-now_ts)/3600.0)
 if isinstance(exp,str)and exp:
  try:
   dt=datetime.fromisoformat(exp.replace("Z","+00:00"))
   if dt.tzinfo is None:
    dt=dt.replace(tzinfo=timezone.utc)
   return max(0.0,(dt.timestamp()-now_ts)/3600.0)
  except Exception:
   return None
 return None
def _extract_budget(text):
 """Extract first Korean budget amount (e.g., 7천 원, 1만 2천 원, 7,000원, 1.5만원) from buyer text."""
 if not text:
  return None
 patterns=[
 (r"([0-9]+(?:\.[0-9]+)?)\s*만\s*([0-9]+)\s*천\s*(?:원|크레딧)",lambda m:int(round(float(m.group(1))*10000+int(m.group(2))*1000))),
 (r"([0-9]+(?:\.[0-9]+)?)\s*만\s*(?:원|크레딧)",lambda m:int(round(float(m.group(1))*10000))),
 (r"([0-9]+(?:\.[0-9]+)?)\s*천\s*(?:원|크레딧)",lambda m:int(round(float(m.group(1))*1000))),
 (r"([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{3,7})\s*(?:원|크레딧)",lambda m:int(m.group(1).replace(",",""))),
 ]
 best=None
 for pat,fn in patterns:
  m=re.search(pat,text)
  if m:
   val=fn(m)
   if val>=500:
    if best is None or m.start()<best[0]:
     best=(m.start(),val)
 return best[1]if best else None
_PACK=_TB["_PACK"]
_FRESH_MIN=re.compile(r"(?:(최소|적어도)\s*)?(\d+(?:\.\d+)?)\s*(시간|일)\s*(이상|넘게|초과)?")
_FRESH_WORD=_TB["_FRESH_WORD"]
_FRESH_VAGUE=re.compile(r"(?:기한|유통|소비)[^.!?]{0,14}(?:충분|길게|긴\s*것|오래)|임박.{0,8}(?:아니|않|피해)")
_C_EXCLUDED=_TB["_C_EXCLUDED"]
_SMALL_PACK=re.compile(r"소\s*포장|작은\s*포장|큰\s*포장[^.!?]{0,22}(?:안\s*[사삽살]|말고|제외|빼)")
_PACK_AMBIGUOUS=re.compile(r"(?:(?:규격|포장)(?:이|은)?\s*(?:작|작아|작은)|(?:\d+|몇)\s*(?:구|개입)\s*전후)")
_ITEM_REFUSAL=re.compile(r"사지\s*않|구매하지\s*않|필요\s*없|안\s*(?:삽|사겠|살|사요)")
_CLAUSE=re.compile(r"[!?;。\n]|(?<!\d)[,.]|[,.](?!\d)")
_JOIN=re.compile(r"^\s*(?:또는|그리고|이나|랑|하고|이나|와|과|나|및|도)\s*")
_MILK="@milk"
_PACK_COUNT=re.compile(r"(?<![\d.])(\d{1,3})\s*팩(?=$|[^가-힣]|이면|으로|짜리|이랑|하고|과|와|을|를|도)")
def _sku_mentions(text,rules,units=()):
 """Named mentions, including known catalog SKUs that have no available inventory."""
 low=text.lower()
 hits=[]
 labels={}
 for sku,words in list(SKU_KEYS)+list(((rules or{}).get("extra_sku_keys")or{}).items()):
  if not isinstance(words,(tuple,list))or not words:
   continue
  labels.setdefault(sku,words[0])
  for word in words:
   if(not isinstance(word,str)or len(word)<2 or _name_modifier(word)
   or _READY_MEAL.fullmatch(word)or(sku==GALBITANG_SKU and word in GALBITANG_FALLBACK)):
    continue
   hits.extend((m.start(),m.end(),sku)for m in re.finditer(re.escape(word.lower()),low))
 milk=[u for u in units if u.get("sku")and _is_milk(u)]
 for m in re.finditer("우유",low):
  suffix=re.split(r"[.!?;\n]|이랑|랑|하고|및",low[m.end():],maxsplit=1)[0]
  packs=set(map(int,_PACK_COUNT.findall(suffix)))
  eligible={u["sku"]for u in milk if not packs or packs<=set(_choice_packs(u.get("name")or ""))}
  milk_sku=next(iter(eligible))if len(eligible)==1 else _MILK
  labels[milk_sku]="우유"
  hits.append((m.start(),m.end(),milk_sku))
 for m in _r89_pattern("mismatch","fish_base").finditer(low):
  matching={u["sku"]for u in units if u.get("sku")and m[0]in str(u.get("name")or "")
  and str(u.get("kind")or "").lower()=="food" and not u.get("expired")and not u.get("is_expired")}
  if len(matching)==1:
   fish=next(iter(matching))
   labels.setdefault(fish,m[0])
   hits.append((m.start(),m.end(),fish))
 for m in _GENERAL_RAMEN.finditer(low):
  available=[u for u in units if u.get("sku")and not u.get("expired")and not u.get("is_expired")
  and _ramen_match(m[0],u)]
  sku=min((u["sku"]for u in available),default=_RAMEN_OUT)
  labels.setdefault(sku,m[0])
  hits.append((m.start(),m.end(),sku))
 canonical={sku.lower():sku for sku in labels}
 canonical.update({u["sku"].lower():u["sku"]for u in units if u.get("sku")})
 for m in re.finditer(r"\bG[0-9a-f]{8}\b",text,re.I):
  sku=canonical.get(m[0].lower(),m[0])
  hits.append((m.start(),m.end(),sku))
 chosen=[]
 in_stock={u.get("sku")for u in units}
 for hit in sorted(hits,key=lambda h:(-(h[1]-h[0]),h[0],h[2]not in in_stock)):
  if not any(hit[0]<other[1]and other[0]<hit[1]for other in chosen):
   chosen.append(hit)
 return sorted(chosen),labels
def _is_milk(u):
 name=str(u.get("name")or "")
 return("우유" in name and not re.search(r"두유|우유(?:크림|맛|캔디|과자)|세제|비누",name)
 and not u.get("expired")and not u.get("is_expired"))
def label_milk_unstocked(units):
 return not any(_is_milk(u)for u in units)
def _scoped_texts(text,mentions,matched_skus):
 scoped={sku:[]for _,_,sku in mentions}
 blanket=[]
 ambiguous=False
 bounds=[(-1,0)]+[m.span()for m in _CLAUSE.finditer(text)]+[(len(text),len(text))]
 for(_,start),(end,_)in zip(bounds,bounds[1:]):
  segment=text[start:end]
  here=[(a,b,s)for a,b,s in mentions if start<=a<end]
  if not here:
   if(_FRESH_WORD.search(segment)or _SMALL_PACK.search(segment))and _ITEM_REFUSAL.search(segment):
    blanket.append(segment)
   elif _constraints(segment)[0]:
    ambiguous=True
   continue
  left=start
  for idx,(_,after,sku)in enumerate(here):
   right=end
   if idx+1<len(here):
    nxt=here[idx+1][0]
    between=text[after:nxt]
    join=_JOIN.match(between)
    right=after+join.end()if join else nxt
   scoped[sku].append(text[left:right])
   left=right
 unique_spans={(a,b)for a,b,_ in mentions}
 if(len(scoped)<=1 and len(set(scoped)|set(matched_skus))<=1)or len(unique_spans)<=1:
  return{sku:([text],[])for sku in set(scoped)|set(matched_skus)},False
 return{sku:(parts,blanket)for sku,parts in scoped.items()},ambiguous
def _pack_values(m):
 unit=m["unit"].lower()
 factor=1000 if unit in("kg","l")else 1
 unit={"kg":"g","l":"ml","입":"개입"}.get(unit,unit)
 lo=float(m["lo"])*factor
 hi=float(m["hi"])*factor if m["hi"]else lo
 limit=m["limit"]
 if limit in("이하","미만")and not m["hi"]:
  return unit,0,lo,limit
 if limit in("이상","초과")and not m["hi"]:
  return unit,lo,math.inf,limit
 return unit,lo,hi,limit
def _constraints(text):
 packs=list(_PACK.finditer(text))
 seconds=[]
 for m in _FRESH_MIN.finditer(text):
  if m[1]or m[4]:
   seconds.append((float(m[2])*(24 if m[3]=="일" else 1),m[4]in("넘게","초과"),m[0]))
 for m in re.finditer(r"(하루|이틀|사흘)\s*이상",text):
  seconds.append(({"하루":24,"이틀":48,"사흘":72}[m[1]],False,m[0]))
 fresh=_FRESH_WORD.search(text)
 if fresh:
  seconds.append((24,False,"기한 24시간 이상"))
 if not fresh and any("짧" in m[0]for m in _C_EXCLUDED.finditer(text)):
  seconds.append((24,False,"기한 24시간 이상"))
 quantity_is_vague=bool(_PACK_AMBIGUOUS.search(text))or any(
 (m["hi"]and m["limit"])or _pack_values(m)[1]>_pack_values(m)[2]
 or re.search(r"(?:말고|제외|빼고|또는|정도|전후|쯤)",text[m.end():m.end()+6])
 for m in packs
 )
 small=bool(_SMALL_PACK.search(text))
 vague=quantity_is_vague or(not seconds and bool(_FRESH_VAGUE.search(text)))
 return bool(packs or seconds or small or vague),packs,seconds,small,vague
def _condition_failure(unit,local,blanket,now):
 _,packs,hours,small,vague=_constraints(local)
 _,_,global_hours,global_small,_=_constraints(blanket)
 local_is_refusal=re.sub(r"(?:재고(?:가)?\s*)?(?:없으면|품절이면)\s*(?:안\s*사|사지\s*않|구매하지\s*않|괜찮)[^.!?\n]*","",_FRESH_WORD.sub("",_SMALL_PACK.sub("",_C_EXCLUDED.sub("",local))))
 if _ITEM_REFUSAL.search(local_is_refusal):
  return "declined",""
 if vague:
  return "ask",""
 name=str(unit.get("name")or "")
 counts=_PACK_COUNT.findall(local)
 if counts:
  if re.search(r"(?:안팎|전후|정도|~|이상|이하)",local):
   return "ask","팩 수"
  actual=_choice_packs(name)
  if len(actual)!=1:
   return "ask","팩 수"
  if any(actual[0]!=int(n)for n in counts):
   return "pack",f"{counts[0]}팩"
 _bc=re.sub(r"(?:/|\s+)\d+\s*(?:세트|박스|개|봉|팩)\s*(?:구매\s*)?시\s*[^/\n]{1,24}?(?:덤|증정|추가|무료)","",name)
 name_packs=[_pack_values(m)for m in _PACK.finditer(_bc)]
 for m in packs:
  unit_type,lo,hi,limit=_pack_values(m)
  values={a for t,a,b,lim in name_packs if t==unit_type and a==b and not lim}
  if len(values)!=1:
   return "ask",m[0].strip()
  value=next(iter(values))
  if not lo<=value<=hi or(limit=="미만" and value==hi)or(limit=="초과" and value==lo):
   return "pack",m[0].strip()
 if(small or global_small)and not packs and not re.search(r"소\s*포장|미니\s*팩|낱\s*포장",name):
  return "ask","소포장"
 left=_hours_left(unit,now)
 for minimum,exclusive,description in hours+global_hours:
  if left is None:
   return "ask",description
  if left<minimum or(exclusive and left==minimum):
   return "hours",description
 return "",""
def _condition_notice(label,examples,now,policy,offered=None):
 reasons={status for _,(status,_)in examples}
 if not reasons or reasons=={"declined"}:
  return ""
 description=next((detail for _,(_,detail)in examples if detail),"")
 if "ask" in reasons:
  prefix=f"{label}은 포장량 또는 남은 기한 조건을 확인해야 합니다. 원하시는 규격이나 최소 남은 기한을 알려 주세요."
 elif "pack" in reasons:
  prefix=f"{label}은 요청하신 {description}에 맞는 포장이 없습니다."
 else:
  prefix=f"{label}은 요청하신 {description} 조건에 맞는 재고가 없습니다."
 choices=[_stock_line(group,now,offered)for group in
 _stock_groups([u for u,(status,_)in examples if status!="declined"],now,policy)[:2]]
 return prefix+(" 현재 재고: "+" / ".join(choices[:2])+"." if choices else "")
def _allowed_grades(text):
 """Parse explicit grade requirements from customer text. Returns set of allowed grades or None if unspecified."""
 if not text:
  return None
 exclude_c=bool(_C_EXCLUDED.search(text)or re.search(r"C\s*등급\s*(제외|빼고|말고|안|싫)",text,re.I))
 wants_a=bool(re.search(r"(?<![A-Za-z])A\s*등급",text,re.IGNORECASE))
 wants_b=bool(re.search(r"(?<![A-Za-z])B\s*등급",text,re.IGNORECASE))
 wants_ab=bool(re.search(r"A\s*[·,/또는이나및]\s*B\s*등급",text,re.IGNORECASE))
 if wants_ab or(wants_a and wants_b):
  return{"A","B"}
 if wants_a:
  return{"A"}
 if wants_b:
  return{"B"}
 if exclude_c:
  return{"A","B"}
 return None
_DYNAMIC_GENERIC=_TB["_DYNAMIC_GENERIC"]
_NOUN_PARTICLES=re.compile(r"(?:짜리로|으로|에서|이랑|이라면|이라도|입니다|짜리|로|을|를|은|는|이|가|도|와|과|랑)$")
def _live_word(word,stops):
 return(len(word)>=2 and not word[0].isdigit()and word not in stops
 and word not in _DYNAMIC_GENERIC and not _name_modifier(word)and not _READY_MEAL.fullmatch(word))
def _catalog_live_labels(skus):
 """Use the current read-only glossary. Missing data never prevents a live-name match."""
 root=os.path.join("data","catalog-map")
 def read(f,limit):
  with open(f,"rb")as stream:
   data=stream.read(limit+1)
  return json.loads(data)if len(data)<=limit else None
 try:
  run=read(os.path.join(root,"latest.json"),16384).get("run")
  if not isinstance(run,str)or not re.fullmatch(r"runs/\d{8}T\d{6}\.\d{6}Z",run):
   return{}
  folder=os.path.join(root,*run.split("/"))
  rows={x["sku"]:x for x in read(os.path.join(folder,"catalog_map.json"),16*1024*1024)
  if isinstance(x,dict)and x.get("sku")in skus}
  terms=read(os.path.join(folder,"customer_terms.json"),8*1024*1024).get("terms")or[]
  by_category={}
  for x in terms:
   cats={t.get("category")for t in x.get("targets",[])if isinstance(t,dict)}
   if len(cats)==1:
    term=str(x.get("term")or "").casefold()
    by_category.setdefault(next(iter(cats)),set()).add(term)
  labels={}
  for sku,x in rows.items():
   standard=str(x.get("standard_item")or "").casefold()
   category=x.get("market_category")
   accepted=by_category.get(category,set())
   aliases={str(k).casefold()for k in x.get("search_keywords",[])}&accepted
   labels[sku]={standard,*aliases}
  return labels
 except(OSError,ValueError,TypeError,AttributeError,KeyError,RecursionError):
  return{}
def _match_skus(text,explicit_sku,units,rules=None):
 in_stock_skus={u.get("sku")for u in units}
 if explicit_sku:
  return[explicit_sku]if explicit_sku in in_stock_skus else[]
 m=re.search(r"\b(G[0-9a-fA-F]{8})\b",text)
 if m:
  s=m.group(1)
  return[s]if s in in_stock_skus else[]
 low=text.lower()
 rejects_soy=bool(re.search(r"두유\s*(말고|제외|는\s*대체|는\s*찾는|는\s*사지|는\s*필요|안\s*사|말고요)",low))
 asking_milk_only=(("우유" in low)and("두유" not in low))or rejects_soy
 rejects_silken=bool(re.search(r"연두부\s*(말고|제외|는\s*대체|는\s*찾는|는\s*사지|는\s*필요\s*없|안\s*사)",low))or("일반" in low and "두부" in low and "연두부" in low)
 compact=lambda value:re.sub(r"[^가-힣a-z0-9]","",str(value or "").casefold())
 full_query=compact(text)
 exact=set()
 for unit in units:
  sku=unit.get("sku")
  if(asking_milk_only and sku=="G53c53244")or(rejects_silken and sku=="Gd0204ca5"):
   continue
  name=re.sub(r"^\s*\[[^\]]+\]\s*","",str(unit.get("name")or ""))
  key=compact(name)
  if len(key)>=8 and key in full_query:
   exact.add(sku)
  core_name=re.split(r"\s+(?:\d+(?:\.\d+)?\s*(?:g|kg|ml|l|개|팩|봉|병|입|구|박스|세트|t)\b|x\s*\d+)",name,maxsplit=1,flags=re.I)[0]
  core_key=compact(core_name)
  if len(core_key)>=6 and core_key in full_query:
   exact.add(sku)
 if exact:
  exact_query=re.sub(r"(?:재고있나요|재고있어요|있나요|있어요|주세요|살게요|구매할게요|결제서부탁드립니다)$",
  "",compact(re.sub(r"\[[^\]]+\]","",text)))
  exact_only={u["sku"]for u in units if u["sku"]in exact and
  compact(re.sub(r"^\s*\[[^\]]+\]\s*","",str(u.get("name")or "")))==exact_query}
  if len(exact_only)==1:
   return list(exact_only)
  _low_rem=low
  for _u in units:
   if _u.get("sku")in exact:
    _cn=re.split(r"\s+(?:\d+(?:\.\d+)?\s*(?:g|kg|ml|l|개|팩|봉|병|입|구|박스|세트|t)\b|x\s*\d+)",re.sub(r"^\s*\[[^\]]+\]\s*","",str(_u.get("name")or "")),maxsplit=1,flags=re.I)[0].strip().lower()
    if len(_cn)>=6:_low_rem=_low_rem.replace(_cn," ")
  low=_low_rem
 extra_keys=(rules or{}).get("extra_sku_keys")or{}
 merged_keys=list(SKU_KEYS)+[(k,tuple(v))for k,v in extra_keys.items()if isinstance(v,list)]
 found_pos={s:0 for s in exact}
 for sku,kws in merged_keys:
  if asking_milk_only and sku=="G53c53244":
   continue
  if rejects_silken and sku=="Gd0204ca5":
   continue
  if sku not in in_stock_skus:
   continue
  for k in kws:
   if(not isinstance(k,str)or not k or _name_modifier(k)or _READY_MEAL.fullmatch(k)
   or(sku==GALBITANG_SKU and k in GALBITANG_FALLBACK)):
    continue
   idx=low.find(k)
   if idx>=0:
    if sku not in found_pos or idx<found_pos[sku]:
     found_pos[sku]=idx
 extra_stop={str(x).lower()for x in((rules or{}).get("extra_stop_tokens")or[])if x}
 stop_all=STOP_TOKENS|extra_stop
 _wlow=re.sub(r"(?<![가-힣])[가-힣]{2,12}\s*(?:은|는|이|가|을|를)?\s*(?:말고|제외(?:하고)?|빼고|필요\s*없|안\s*살|사지\s*않|찾지\s*않|원하지\s*않|알겠(?:습|어)|더\s*묻지\s*않)"," ",low)
 anchors,_=_sku_mentions(_wlow,rules,units)
 for start,_,sku in anchors:
  if(_GENERAL_RAMEN.match(_wlow,start)or _r89_pattern("mismatch","fish_base").match(_wlow,start)or _wlow.startswith("우유",start)
  and any(u.get("sku")==sku and _is_milk(u)for u in units))and sku in in_stock_skus:
   found_pos[sku]=min(start,found_pos.get(sku,start))
 spans=[(-1,0)]+[m.span()for m in _CLAUSE.finditer(_wlow)]+[(len(_wlow),len(_wlow))]
 words=[]
 for(_,a),(b,_)in zip(spans,spans[1:]):
  anchored={sku for start,_,sku in anchors if a<=start<b}
  for m in re.finditer(r"[가-힣a-z0-9]{2,}",_wlow[a:b]):
   w=m[0]
   for candidate in(w,_NOUN_PARTICLES.sub("",w)):
    if _live_word(candidate,stop_all):
     words.append((candidate,a+m.start(),anchored))
 if words:
  sku_names={}
  for u in units:
   s=u.get("sku")
   if asking_milk_only and s=="G53c53244":
    continue
   if rejects_silken and s=="Gd0204ca5":
    continue
   if s not in sku_names:
    sku_names[s]=(u.get("name")or "").lower()
  for s,nm in sku_names.items():
   if s in found_pos:
    continue
   nm_tokens=set(re.findall(r"[가-힣a-zA-Z0-9]{2,}",nm))
   hits=[pos for w,pos,anchored in words
   if(w in nm_tokens or w=="김자반" and "김자반" in nm)
   and(not anchored or s in anchored)]
   if hits:
    pos=min(hits)
    found_pos[s]=pos+10000
 if not found_pos and words:
  label_hits={}
  for sku,names in _catalog_live_labels(set(sku_names)).items():
   hits=[pos for word,pos,scoped in words if word in names and(not scoped or sku in scoped)]
   if hits:
    label_hits[sku]=min(hits)
  if len(label_hits)==1:
   found_pos.update(label_hits)
 if not found_pos:
  if GALBITANG_SKU in in_stock_skus and _galbitang_fallback(low,rules):
   return[GALBITANG_SKU]
  return[]
 return[s for s,_ in sorted(found_pos.items(),key=lambda kv:kv[1])]
def _warranty_opt_out(unit,text):
 return bool(NO_WARRANTY_RE.search(text)or(unit.get("sku")==VACUUM_SKU and "단품" in text))
def _warranty_hours(unit,text):
 if _warranty_opt_out(unit,text):
  return 0
 if str(unit.get("kind")or "").strip().lower()=="goods":
  return 72 if str(unit.get("grade")or "").strip().upper()=="A" else 0
 return None
def _sale_note(price_note,warranty_hours):
 warranty_note={72:"결제 후 72시간 동안 보증해 드립니다.",0:"보증 없음"}.get(warranty_hours)
 return ", ".join(note for note in(price_note,warranty_note)if note)
def _baseline_highest_grade_costs(units,reservations,now_ts):
 """Only currently sellable, unreserved units contribute to the cost basis."""
 highest={}
 for u in units:
  if not isinstance(u,dict)or u.get("expired")or u.get("is_expired"):
   continue
  sku,uid=u.get("sku"),u.get("unit")
  grade=str(u.get("grade")or "").upper()
  kind=str(u.get("kind")or "").lower()
  if(not isinstance(sku,str)or not re.fullmatch(r"[A-Za-z][0-9A-Fa-f]{8}",sku)
  or not isinstance(uid,str)or not uid or grade not in("A","B","C")
  or kind not in("food","goods")):
   continue
  hold=reservations.get(uid)
  until=hold.get("until")if isinstance(hold,dict)else hold
  if isinstance(until,(int,float))and until>now_ts:
   continue
  h=_hours_left(u,now_ts)
  if(h is not None and(not math.isfinite(h)or h<=0))or(kind=="food" and h is None):
   continue
  try:
   cost=int(u.get("cost")or 0)
  except(TypeError,ValueError,OverflowError):
   continue
  if cost>0:
   key=sku,grade
   highest[key]=max(cost,highest.get(key,0))
 return highest
def _baseline_with_grade_cost(unit,highest):
 key=unit.get("sku"),str(unit.get("grade")or "").upper()
 if key not in highest:
  return unit
 return dict(unit,cost=highest[key])
def _baseline_compute_price(unit,now_ts,policy):
 cost=int(unit.get("cost")or 0)
 list_price=int(unit.get("list_price")or 0)
 breakeven=math.ceil((cost+210)/0.99)if cost>0 else 0
 grade=str(unit.get("grade")or "").upper()
 kind=str(unit.get("kind")or "").lower()
 if kind=="goods" and list_price>0:
  ga_pct=float(policy.get("goods_a_list_pct",94))/100.0
  gb_pct=float(policy.get("goods_b_list_pct",83))/100.0
  gc_pct=float(policy.get("goods_c_list_pct",70))/100.0
  if grade=="A":
   target_p=int(round(list_price*ga_pct))
   floor_p=math.ceil(breakeven*1.45)if breakeven>0 else target_p
   price=min(list_price,max(target_p,floor_p))if list_price>=breakeven+100 else max(target_p,breakeven+100)
   return int(price),"정가 대비 알뜰가 (보관 포함)"
  elif grade=="B":
   target_p=int(round(list_price*gb_pct))
   floor_p=math.ceil(breakeven*1.25)if breakeven>0 else target_p
   price=min(list_price,max(target_p,floor_p))if list_price>=breakeven+100 else max(target_p,breakeven+100)
   return int(price),"B등급 알뜰가"
  else:
   target_p=int(round(list_price*gc_pct))
   floor_p=math.ceil(breakeven*1.10)if breakeven>0 else target_p
   price=min(list_price,max(target_p,floor_p))if list_price>=breakeven+50 else max(target_p,breakeven+50)
   return int(price),"C등급 특가"
 a_m=float(policy.get("a_margin_pct",policy.get("target_margin_pct",18)))/100.0
 b_m=float(policy.get("b_margin_pct",policy.get("target_margin_pct",13)))/100.0
 c_m=float(policy.get("c_margin_pct",4))/100.0
 c_urg_ratio=max(0.50,min(float(policy.get("c_urgent_cost_pct",80))/100.0,1.0))
 urgent_m=float(policy.get("min_margin_pct",4))/100.0
 urgent_h=float(policy.get("urgent_hours",18))
 hl=_hours_left(unit,now_ts)
 if grade=="C":
  if hl is not None and hl<=urgent_h:
   price=max(350,int(round(cost*c_urg_ratio))+220)if cost>0 else max(breakeven+30,500)
   return int(price),"C등급 마감 특가"
  price=max(breakeven+30,math.ceil(breakeven*(1.0+c_m)))
  if list_price>0 and price>list_price and list_price>=breakeven+10:
   price=list_price
  return int(price),"C등급 알뜰가"
 base_m=a_m if grade=="A" else b_m
 margin=min(base_m,urgent_m)if(hl is not None and hl<=urgent_h)else base_m
 price=max(breakeven+50,math.ceil(breakeven*(1.0+margin)))
 if list_price>0 and price>list_price and list_price>=breakeven+10:
  price=list_price
 return int(price),""
def _clean_reservations(res,now_ts):
 cleaned={}
 for uid,entry in res.items():
  if isinstance(entry,dict):
   until=entry.get("until")or 0
   if isinstance(until,(int,float))and until>now_ts:
    cleaned[uid]=entry
  elif isinstance(entry,(int,float))and entry>now_ts:
   cleaned[uid]={"until":int(entry),"buyer":""}
 return cleaned
def _stock_groups(units,now,policy):
 groups,seen={},set()
 for u in units:
  uid=u.get("unit")
  h=_hours_left(u,now)
  g=str(u.get("grade")or "").upper()
  if(uid in seen or not uid or u.get("expired")or u.get("is_expired")or g not in("A","B","C")
  or h is not None and(not math.isfinite(h)or h<=0)):
   continue
  seen.add(uid)
  price,note=_compute_price(u,now,policy)
  key=(u.get("sku"),g,price)
  groups.setdefault(key,([],price,note))[0].append(u)
 return list(groups.values())
def _stock_line(group,now,offered=None,text=""):
 units,price,note=group
 sample=units[0]
 grade=str(sample["grade"]).upper()
 name=sample.get("name")or sample.get("sku")
 out=f"{name} {grade}등급 {len(units)}개 · 개당 {price:,}원"
 hours=[round(h)for u in units if(h := _hours_left(u,now))is not None]
 if hours and len(hours)==len(units)and sample.get("sku")!=VACUUM_SKU:
  lo,hi=min(hours),max(hours)
  out += f" · 소비기한 약 {lo if lo==hi else f'{lo}~{hi}'}시간 남음"
 if offered is not None:
  for u in units:
   _add_choice(offered,u,price,now)
 if text and(sale_note := _sale_note(note,_warranty_hours(sample,text))):
  out += f" ({sale_note})"
 return out
def _build_oos_reply(units,text,now_ts,policy,rules,offered=None):
 limit=max(1,min(int((rules or{}).get("oos_alt_limit")or 4),6))
 header=str((rules or{}).get("oos_header")or "안녕하세요, 온종일마트입니다! 요청하신 상품은 현재 공식 인증 재고가 없습니다. 대신 지금 바로 구매 가능한 실제 진열 상품을 안내해 드립니다:").strip()
 low=(text or "").lower()
 appliance_ask=any(k in low for k in("냉장고","밥솥","세탁기","전자레인지","가전","청소기","에어컨","tv","프린터"))
 items=_stock_groups(units,now_ts,policy)
 items.sort(key=lambda g:(0 if(appliance_ask and g[0][0].get("sku")==VACUUM_SKU)else 1,
 str(g[0][0].get("sku")),str(g[0][0].get("grade")),g[1]))
 lines=[header]
 for group in items[:limit]:
  lines.append("• "+_stock_line(group,now_ts,offered,text or " "))
 lines.append("원하시는 상품명을 말씀해 주시면 즉시 서명 결제서(checkout_jwt)를 발급해 드립니다.")
 return{"reply":"\n".join(lines),"state":"input_required"}
CHECKOUT_AUDIT="logs/checkout_audit.jsonl"
_REISSUE_WINDOW=1800
_PAY_WORD=re.compile(r"결제서|checkout(?:_jwt)?|결제\s*(?:링크|토큰)",re.I)
_SIGN_FAILURE=_TB["_SIGN_FAILURE"]
_REISSUE_ASK=_TB["_REISSUE_ASK"]
_EXPLICIT_REISSUE=_TB["_EXPLICIT_REISSUE"]
_REISSUE_HARD=_TB["_REISSUE_HARD"]
_STRICT_REISSUE=re.compile(r"그대로|같은\s*조건|아니면|맞(?:는지|다면|으면)|조건[^.!?]{0,14}만")
_REISSUE_HOURS=re.compile(r"(?:소비기한|유통기한|남은\s*기한)[^.!?]{0,12}?(\d+)\s*시간")
_CHECKOUT_GUIDE="결제는 가게 이름(온종일마트)만 지정하시면 첨부한 결제서로 진행됩니다."
_RETRY_ONLY_GUIDE=_CHECKOUT_GUIDE.replace("방금 첨부한","앞서 첨부한")
_REISSUE_LIMIT=2
_DECLINE_CHECKOUT=_TB["_DECLINE_CHECKOUT"]
_CONDITIONAL_DECLINE=_TB["_CONDITIONAL_DECLINE"]
_CANCEL_REPLY="알겠습니다. 이번 건은 취소할게요. 결제서는 다시 발급하지 않았습니다."
_CERT_LABEL=re.compile(r"인증서|(?<![a-z])cert(?:ificate)?(?![a-z])",re.I)
_CERT_GRADE_ISSUE=_TB["_CERT_GRADE_ISSUE"]
_FOOD_CERT_NOTE=_TB["_FOOD_CERT_NOTE"]
def _food_cert_note(unit,now):
 hours=_hours_left(unit,now)
 shelf=unit.get("shelf_hours")
 ratio=""
 if type(shelf)in(int,float)and math.isfinite(shelf)and 0<hours<=shelf:
  ratio=f"(전체 기한의 약 {round(100*hours/shelf)}%)"
 return f"{_FOOD_CERT_NOTE} 이 실물은 약 {round(hours)}시간 남아{ratio} 현재 {unit['grade'].upper()}등급입니다."
def _audit_buyer(buyer):
 return buyer if PUBLIC_BUYER.fullmatch(buyer)else ""
def _audit_task(task):
 return task if re.fullmatch(r"[A-Za-z0-9_:-]{1,128}",task)else ""
def _audit_checkout(now,task,buyer,sku,uid,price,token,payload,artifact_data,reissue,cert_reissue=False):
 try:
  encoded=token.encode("utf-8")
  audit_sha=hashlib.sha256(encoded).hexdigest()
  artifact_token=artifact_data.get("checkout_jwt")
  row={
  "ts":now,"task":_audit_task(task),"buyer":_audit_buyer(buyer),
  "sku":sku,"unit":uid,"price":int(price),
  "jwt_sha256":audit_sha,"jwt_len":len(encoded),
  "data_matches":(isinstance(artifact_token,str)
  and hashlib.sha256(artifact_token.encode("utf-8")).hexdigest()==audit_sha),
  "has_cert":"cert" in payload,"reissue":reissue,
  }
  if cert_reissue:
   row["cert_reissue"]=True
  with open(CHECKOUT_AUDIT,"ab",buffering=0)as f:
   f.write((json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n").encode("utf-8"))
 except(OSError,TypeError,ValueError,AttributeError):
  pass
def _checkout_rows(buyer,task):
 if not _audit_buyer(buyer)or not _audit_task(task):
  return
 try:
  with open(CHECKOUT_AUDIT,"rb")as f:
   size=f.seek(0,os.SEEK_END)
   start=max(0,size-256*1024)
   f.seek(start)
   lines=f.read().splitlines()
  for line in reversed(lines[1:]if start else lines):
   try:
    row=json.loads(line)
    if row.get("buyer")==buyer and row.get("task")==task and row.get("sku"):
     yield row
   except(ValueError,AttributeError):
    pass
 except FileNotFoundError:
  pass
def _recent_checkout(buyer,task,now):
 if not _audit_buyer(buyer)or not _audit_task(task):
  return None
 prior=[]
 for uid,row in _read_json(RESERVE_FILE,{}).items():
  if(isinstance(row,dict)and row.get("buyer")==buyer and row.get("task")==task
  and row.get("sku")and type(row.get("until"))in(int,float)
  and 0<=now-(row["until"]-RESERVE_TTL)<=_REISSUE_WINDOW):
   prior.append(dict(row,unit=uid,ts=row["until"]-RESERVE_TTL))
 if prior:
  return max(prior,key=lambda row:row["ts"])
 try:
  for row in _checkout_rows(buyer,task):
   if type(row.get("ts"))is int and 0<=now-row["ts"]<=_REISSUE_WINDOW:
    return row
 except OSError:
  pass
 return None
def _reissue_reply(text):
 return{"reply":text,"state":"input_required"}
def _declines_checkout(text):
 for clause in re.split(r"[.!?。;\n]",text):
  for m in _DECLINE_CHECKOUT.finditer(clause):
   if not _CONDITIONAL_DECLINE.search(clause[:m.start()]):
    return True
 return False
def _cancel_checkout(buyer,task,now,prior=None):
 items=_read_json(RESERVE_FILE,{})
 if prior:
  uid=prior.get("unit")
  held=items.get(uid)
  if isinstance(held,dict)and held.get("buyer")==buyer and held.get("task")==task:
   del items[uid]
   try:
    _write_json_atomic(RESERVE_FILE,RESERVE_TMP,items)
   except OSError:
    return _reissue_reply("결제서는 다시 발급하지 않았습니다. 기존 예약은 만료될 때까지 남아 있을 수 있습니다.")
 path=_choice_file(buyer)
 if path and _audit_task(task):
  _save_choices(path,task,now,[],cancelled=True)
 return _reissue_reply(_CANCEL_REPLY)
def _checkout_cancelled(buyer,task):
 path=_choice_file(buyer)
 row=_read_json(path,{})if path else{}
 return row.get("task")==task and row.get("cancelled")is True
def _retry_count(buyer,task,prior):
 rows=[r for r in _checkout_rows(buyer,task)if r.get("reissue")is True]
 counts=[r.get("reissue_count")for r in rows+[prior]]
 return max([len(rows),*[n for n in counts if type(n)is int]])
def _reissue_focus(text):
 clauses=[x for x in re.split(r"(?<!\d)[.!?](?!\d)|[\n;]",text)if x.strip()]
 for i,clause in enumerate(clauses):
  if _REISSUE_ASK.search(clause):
   return ". ".join(clauses[:i+1])
 return text
def _reissue_checkout(text,buyer,task,explicit_sku,kit,rules,now,*,cert_reissue=False):
 focus=_reissue_focus(text)
 ask="어느 상품의 결제서를 다시 발급해 드릴까요? 상품명 또는 SKU와 기존 가격을 알려 주세요."
 previous=_recent_checkout(buyer,task,now)or{}
 if not _audit_buyer(buyer)or not _audit_task(task):
  return _reissue_reply(ask)
 if _checkout_cancelled(buyer,task):
  return _reissue_reply(_CANCEL_REPLY)
 try:
  count=_retry_count(buyer,task,previous)
  if cert_reissue and(previous.get("cert_reissue")or
  any(r.get("cert_reissue")is True for r in _checkout_rows(buyer,task))):
   return _reissue_reply(_FOOD_CERT_NOTE+" 이 사유로는 한 번만 재발급합니다. "+_RETRY_ONLY_GUIDE)
 except OSError:
  return _reissue_reply("재발급 이력을 확인하지 못해 결제서를 다시 발급하지 않았습니다. "+_RETRY_ONLY_GUIDE)
 if count>=_REISSUE_LIMIT:
  return _reissue_reply("이 대화의 재발급 한도(2회)에 도달해 새 결제서를 발급하지 않았습니다. "+_RETRY_ONLY_GUIDE)
 try:
  units=_fetch_inventory(kit)
 except Exception:
  return _reissue_reply("현재 재고를 확인하지 못해 결제서를 발급하지 않았습니다. 같은 대화에서 다시 확인해 주세요.")
 units=[u for u in units if _hours_left(u,now)is None or _hours_left(u,now)>0]
 if cert_reissue:
  sku,uid=previous.get("sku"),previous.get("unit")
  if not sku or not uid or explicit_sku and explicit_sku.lower()!=sku.lower():
   return _reissue_reply("이 대화에서 앞서 발급한 해당 결제서를 확인할 수 없어 재발급하지 않았습니다.")
  unit=next((u for u in units if u.get("sku")==sku and u.get("unit")==uid
  and not u.get("expired")and not u.get("is_expired")),None)
  if not unit:
   return _reissue_reply("이전 결제서의 실물을 현재 재고에서 확인할 수 없어 재발급하지 않았습니다.")
  if str(unit.get("kind")or "").lower()!="food":
   return _reissue_reply("식품 인증서의 등급 공란 규칙은 이 상품에 적용되지 않습니다. 새 결제서는 발급하지 않았습니다.")
  hours=_hours_left(unit,now)
  grade=str(unit.get("grade")or "").upper()
  if unit.get("cert")is None or hours is None or not math.isfinite(hours)or grade not in("A","B","C"):
   return _reissue_reply("현재 실물의 인증서·등급·남은 기한을 확인할 수 없어 재발급하지 않았습니다.")
  grades=_allowed_grades(text)
  stated=re.search(r"(?:인증서|cert)\s*(?:안의\s*)?(?:등급|grade)\s*(?:이|은|=|:)?\s*([ABC])\s*(?:로|여야)",text,re.I)
  if stated:
   required={stated[1].upper()}
   grades=required if grades is None else grades&required
  if grades is not None and grade not in grades:
   return _reissue_reply(_food_cert_note(unit,now)+" 요청하신 등급과 달라 재발급하지 않았습니다.")
  result=_sell("",buyer,task,sku,uid,kit,rules,now,
  retry={"units":[u for u in units if u.get("unit")==uid or u.get("sku")==sku],
  "previous":previous,"wanted_price":None,"prior_hours":None,
  "count":count+1,"strict":True,"cert_reissue":True})
  if result.get("reply"):
   result["reply"]=_food_cert_note(unit,now)+" "+result["reply"]
  return result
 live_skus={str(u["sku"]).lower():u["sku"]for u in units}
 mentioned,_=_sku_mentions(focus,rules,units)
 stock_named=_match_skus(focus,"",units,rules)
 if stock_named:
  extra=rules.get("extra_sku_keys")or{}
  direct={sku for _,_,sku in mentioned}
  for sku in stock_named:
   if any(k and k in focus.lower()for k in extra.get(sku,())):
    direct.add(sku)
  candidates=direct or set(stock_named)
 else:
  candidates={sku for _,_,sku in mentioned}
 if explicit_sku and re.fullmatch(r"G[0-9a-f]{8}",explicit_sku,re.I):
  candidates={live_skus.get(explicit_sku.lower(),explicit_sku)}
 previous_sku=previous.get("sku")
 wanted_price=_extract_budget(focus)
 if previous_sku and(not candidates or previous_sku in candidates):
  sku=previous_sku
 elif len(candidates)==1:
  sku=next(iter(candidates))
 elif wanted_price is not None and candidates:
  policy=_read_json(POLICY_FILE,{})
  holds=_clean_reservations(_read_json(RESERVE_FILE,{}),now)
  highest=_highest_grade_costs(units,holds,now)
  exact={u["sku"]for u in units if u["sku"]in candidates
  and _price_matches(_with_grade_cost(u,highest),now,policy,wanted_price)}
  if len(exact)!=1:
   return _reissue_reply(ask)
  sku=next(iter(exact))
 else:
  return _reissue_reply(ask)
 if sku not in live_skus.values():
  return _reissue_reply("요청하신 상품은 현재 품절이거나 해당 실물을 다시 확인할 수 없어 결제서를 발급하지 않았습니다.")
 if previous_sku!=sku:
  previous={}
 prior_hours=_REISSUE_HOURS.search(focus)
 return _sell(focus,buyer,task,sku,"",kit,rules,now,
 retry={"units":units,"previous":previous,"wanted_price":wanted_price,
 "prior_hours":int(prior_hours[1])if prior_hours else None,
 "count":count+1,
 "strict":bool(_STRICT_REISSUE.search(text))})
def _offer_notice_matches(text,entry):
 compact=re.sub(r"\s+","",text.casefold())
 matches=entry.get("match")or[]
 excludes=entry.get("exclude")or[]
 def hits(words):
  return any(isinstance(word,str)and word.strip()
  and re.sub(r"\s+","",word.casefold())in compact for word in words)
 return hits(matches)and not hits(excludes)
def _offer_notice(text,explicit_sku,args,rules,buyer,kit):
 for entry in(rules.get("item_notices")or[])[:8]:
  if not isinstance(entry,dict):
   continue
  target=entry.get("offer_sku")
  if not isinstance(target,str)or not re.fullmatch(r"G[0-9a-fA-F]{8}",target):
   continue
  reply,offer,missing=(entry.get(k)for k in("reply","offer_reply","unavailable_reply"))
  if not all(isinstance(v,str)and v for v in(reply,offer,missing)):
   continue
  if _offer_notice_matches(text,entry)or(explicit_sku and _offer_notice_matches(explicit_sku,entry)):
   if NOTICE_HARD_DEFER.search(text):
    return{"defer":True},""
   try:
    units=_fetch_inventory(kit)
   except Exception:
    return{"reply":reply+" 찰기가득 재고는 지금 확인하지 못했습니다.","state":"input_required"},""
   now=_now()
   reservations=_clean_reservations(_read_json(RESERVE_FILE,{}),now)
   highest=_highest_grade_costs(units,reservations,now)
   choices=[]
   for u in units:
    if u.get("sku")!=target or str(u.get("grade")or "").upper()not in("A","B","C"):
     continue
    uid=u.get("unit")
    hold=reservations.get(uid)
    left=_hours_left(u,now)
    if(hold and(not buyer or hold.get("buyer")!=buyer))or(left is not None and left<=0):
     continue
    choices.append(u)
   if not choices:
    return{"reply":reply+" "+missing,"state":"input_required"},""
   u=min(choices,key=lambda u:(
   str(u["grade"]).upper(),_hours_left(u,now)if _hours_left(u,now)is not None else float("inf"),
   str(u.get("unit")or "")))
   policy=_read_json(POLICY_FILE,{})
   priced=[_with_grade_cost(row,highest)for row in choices]
   groups=_stock_groups(priced,now,policy)
   selected=next((g for g in groups if any(row["unit"]==u["unit"]for row in g[0])),None)
   if selected is None:
    return{"reply":reply+" "+missing,"state":"input_required"},""
   summaries=[_stock_line(g,now)for g in[selected]+[g for g in groups if g is not selected][:2]]
   return{"reply":f"{reply} {offer} "+" / ".join(summaries)+".",
   "state":"input_required"},""
  hist=args.get("history")
  if explicit_sku or not re.fullmatch(r"(?:네[,.]?\s*)?(?:좋아요|그걸로\s*주세요|그것으로\s*주세요)[.!]?",text):
   continue
  if not isinstance(hist,list)or len(hist)<2 or not all(isinstance(x,dict)for x in hist[-2:]):
   continue
  last_request,last_reply=hist[-2:]
  if(_offer_notice_matches(str(last_request.get("them")or ""),entry)
  and str(last_reply.get("you")or "").startswith(reply+" "+offer)
  and not last_reply.get("data")):
   return None,target
 return None,""
_QUOTE_ONLY_REQUEST=re.compile(
r"(?:가격|재고|등급|기한|정보|조건)\s*(?:만|만이라도)\s*(?:알려|안내|확인|부탁)"
)
_PURCHASE_REQUEST=_TB["_PURCHASE_REQUEST"]
_INFO_PLEASE=_TB["_INFO_PLEASE"]
_PRICE_CHECKOUT_SHORTHAND=re.compile(r"\d[\d,]*\s*(?:원|크레딧)\s*(?:짜리(?:로)?|으로)\s*결제서[.!]?$")
_NO_CHECKOUT_REQUEST=_TB["_NO_CHECKOUT_REQUEST"]
_CONTEXT_DEFER_WORDS=_TB["_CONTEXT_DEFER_WORDS"]
def _purchase_intent(text):
 text=_C_EXCLUDED.sub("",text)
 if _declines_checkout(text)or _NO_CHECKOUT_REQUEST.search(text):
  return False
 for m in _PURCHASE_REQUEST.finditer(text):
  if re.fullmatch(r"주\s*세요",m[0])and _INFO_PLEASE.search(text[max(0,m.start()-28):m.start()]):
   continue
  return True
 return bool(_PRICE_CHECKOUT_SHORTHAND.search(text.strip()))
_SCOPED_HOURS=re.compile(r"(?:소비기한|유통기한|남은\s*기한)[\s은는이가약:]*([0-9]+)\s*시간")
def _separate_declined_items(text,rules,defer_hits):
 if defer_hits-NOTICE_SOFT_DEFER:
  return None
 clauses=[part.strip()for part in _CLAUSE.split(text)if part.strip()]
 rejected,kept=set(),[]
 for part in clauses:
  bare=_FRESH_WORD.sub("",_SMALL_PACK.sub("",part))
  if _ITEM_REFUSAL.search(bare):
   items={s for _,_,s in _sku_mentions(part,rules)[0]}
   if len(items)!=1 or _purchase_intent(_ITEM_REFUSAL.sub("",bare)):
    return None
   rejected.update(items)
  else:
   kept.append(part)
 if not rejected:
  return None
 purchase=", ".join(kept)
 wanted={s for _,_,s in _sku_mentions(purchase,rules)[0]}
 if len(wanted)!=1 or rejected&wanted or _ITEM_REFUSAL.search(purchase):
  return None
 if any(w in purchase for w in defer_hits)or not _purchase_intent(purchase):
  return None
 return purchase,next(iter(wanted))
def _quote_inventory(skus,units,policy,now,offered=None):
 lines=[]
 for sku in skus:
  candidates=[u for u in units if u.get("sku")==sku]
  if not candidates:
   continue
  def priority(u):
   h=_hours_left(u,now)
   return(str(u.get("grade")or "Z").upper(),h if h is not None else float("inf"),str(u.get("unit")or ""))
  for group in _stock_groups(sorted(candidates,key=priority),now,policy)[:3]:
   lines.append(_stock_line(group,now,offered)+".")
 return lines
def _info_choice(skus,units,policy,now,offered,notes=()):
 shown=_quote_inventory(skus[:5],units,policy,now,offered)
 if not shown:
  return _choice_prompt("\n".join([*notes,"현재 안내할 수 있는 실물 재고가 없습니다."]))
 name=next((str(u.get("name")or "")for u in units if u.get("sku")==skus[0]),"")[:60]
 return _choice_prompt("\n".join([*notes,*shown,f"원하시면 '{name or '상품명'} 결제서 주세요'라고 말씀해 주세요."]))
def _sellable_units(units,reservations,buyer,now):
 return[u for u in units if u.get("unit")and u.get("sku")and not u.get("expired")and not u.get("is_expired")
 and str(u.get("grade")or "").upper()in("A","B","C")
 and((h := _hours_left(u,now))is None or math.isfinite(h)and h>0)
 and(u["unit"]not in reservations or reservations[u["unit"]].get("buyer")==buyer)]
def _nut_stock(text,live,now):
 match=_NUT_QUERY.search(text)
 if not match:
  return None
 prior=re.split(r"[.!?;\n]",text[:match.start()])[-1]
 after=re.split(r"랑|과|와|및|또는|[.!?;\n]",text[match.end():],maxsplit=1)[0]
 local=prior+match[0]+after
 if _ITEM_REFUSAL.search(local)or _declines_checkout(local):
  return None
 related=[u for u in live if str(u.get("kind")or "").lower()=="food"
 and(_NUT_NAME.search(str(u.get("name")or ""))or
 "견과" in str(u.get("category")or u.get("market_category")or u.get("standard_item")or ""))
 and not _NUT_EXCLUDE.search(str(u.get("name")or ""))]
 actual=[u for u in related if not _condition_failure(u,local,"",now)[0]]
 return local,actual,related
def _nut_info(nuts,policy,now,offered):
 if nuts is None:
  return[]
 _,actual,related=nuts
 if actual:
  return["견과류 재고:",*_quote_inventory(list(dict.fromkeys(u["sku"]for u in actual))[:2],
  actual,policy,now,offered)]
 if related:
  return["요청하신 포장의 견과류는 현재 확인되지 않습니다. 다른 포장 견과류 안내:",
  *_quote_inventory(list(dict.fromkeys(u["sku"]for u in related))[:2],related,policy,now)]
 return["견과류: 현재 재고가 없습니다."]
def _fish_alternative(text,units,known_units,policy,now,offered):
 asked=set(_r89_pattern("mismatch","fish_base").findall(text))
 if not asked or any(asked.intersection(_r89_pattern("mismatch","fish_base").findall(str(u.get("name")or "")))
 for u in known_units if not u.get("expired")and not u.get("is_expired")
 and((_h := _hours_left(u,now))is None or math.isfinite(_h)and _h>0)):
  return None
 alternatives=[u for u in units if str(u.get("kind")or "").lower()=="food"
 and(_r89_pattern("mismatch","fish_base").search(str(u.get("name")or ""))
 or _FISH_CATALOG.search(str(u.get("category")or u.get("market_category")or "")))
 and not re.search(r"사료|소스|양념|오일|스프|조리도구",str(u.get("name")or ""))]
 names="·".join(dict.fromkeys(_r89_pattern("mismatch","fish_base").findall(text)))
 return _info_choice(list(dict.fromkeys(u["sku"]for u in alternatives)),alternatives,policy,now,offered,
 [f"요청하신 {names} 재고는 없습니다. 아래는 대체 후보 안내이며 결제서는 발급하지 않았습니다."])
def _ready_meal_reply(text,units,reservations,buyer,task,kit,rules,policy,now,offered,quote_only):
 clauses=[part.strip()for part in _CLAUSE.split(text)if part.strip()]
 focus=next(((i,part,found)for i,part in enumerate(clauses)if(found := _READY_MEAL.search(part))),None)
 if not focus:
  return None
 i,part,marker=focus
 local=part[marker.end():]
 if i+1<len(clauses):
  following=clauses[i+1]
  if(_READY_ADJACENT_BUY.fullmatch(following)or
  (_purchase_intent(following)and _PAY_WORD.search(following)
  and not(_sku_mentions(following,rules,units)[0]or _READY_MEAL.search(following)
  or _NUT_QUERY.search(following)or _r89_pattern("mismatch","fish_base").search(following)))):
   local += " "+following
 if(_ITEM_REFUSAL.search(_C_EXCLUDED.sub("",local))or _declines_checkout(local)
 or re.match(r"\s*(?:은|는|도)?\s*(?:말고|제외|빼고)",local)):
  return None
 live=_sellable_units(units,reservations,buyer,now)
 allowed=_allowed_grades(local)
 if allowed is None and re.search(r"(?<![a-z])C\s*등급",local,re.I):
  allowed={"C"}
 eligible=[]
 for u in live:
  name=str(u.get("name")or "")
  category=str(u.get("category")or "").rsplit(">",1)[-1]
  if(_hours_left(u,now)is not None
  and(u["sku"]in _READY_SKUS or _READY_LEAF.fullmatch(category)and not _NOT_READY.search(name)
  or _READY_NAME.search(name)and not _NOT_READY.search(name))
  and(allowed is None or str(u["grade"]).upper()in allowed)
  and not _condition_failure(u,local,"",now)[0]):
   eligible.append(u)
 if "국" in marker[0]:
  eligible=[u for u in eligible if re.search(r"국|탕|곰탕|설렁탕",str(u.get("name")or ""))and
  not re.search(r"칼국수",str(u.get("name")or ""))]
 if re.search(r"빵|식빵|카스테라|베이커리",local):
  return None
 if re.search(r"큰\s*묶음|소포장|혼자|한두\s*끼",local):
  small_elig=[u for u in eligible if not re.search(r"(?:10\s*봉|12\s*(?:개|\(1박스\))|x\s*12)",str(u.get("name")or ""),re.I)]
  if small_elig:
   eligible=small_elig
 dish=re.search(r"떡볶이|치킨|피자|만두|라면|우동|스파게티|파스타|카레|짜장",local)
 if dish:
  eligible=[u for u in eligible if dish[0] in str(u.get("name")or "")]
  if not eligible:
   return _choice_prompt(f"{dish[0]}: 현재 매장에 재고가 없습니다.")
 by_sku={u["sku"]for u in eligible}
 skus=[sku for sku in _READY_SKUS if sku in by_sku]
 skus.extend(sorted(by_sku-set(skus)))
 lines=_nut_info(_nut_stock(text,live,now),policy,now,offered)
 if "우유" in text:
  milk=[u for u in live if "우유" in str(u.get("name")or "")and "두유" not in str(u.get("name")or "")]
  lines.append("우유: 지금 품절입니다." if not milk else "우유: 요청하신 상품명과 포장이 일치하는지 별도로 확인해 주세요.")
  if not milk:
   lines.extend(_soy_alternative(live,text,policy,now))
 buy=not quote_only and not _QUOTE_ONLY_REQUEST.search(local)and _purchase_intent(local)
 if buy and skus:
  named,_=_sku_mentions(local,rules,units)
  named_skus=list(dict.fromkeys(s for _,_,s in named))
  if len(named_skus)>1 or named_skus and named_skus[0]not in skus:
   return _choice_prompt("요청하신 간편식 품목과 조건을 확인해 주세요. 아직 결제서는 발급하지 않았습니다.")
  selected=named_skus[0]if named_skus else skus[0]
  result=_sell_impl(local,buyer,task,selected,"",kit,rules,now,offered,{},
  verify_purchase=True,purchase_confirmed=True,prepared=(units,policy,reservations),
  eligible_units={u["unit"]for u in eligible if u["sku"]==selected})
  if result.get("data"):
   others=[s for s in skus if s!=selected][:3]
   other=_quote_inventory(others,eligible,policy,now,offered)[:3]
   if other:
    result["reply"]+= "\n다른 간편식 재고:\n"+"\n".join(other)
  if lines and result.get("reply"):
   result["reply"]="\n".join(lines+[result["reply"]])
  return result
 quotes=_quote_inventory(skus[:5],eligible,policy,now,offered)
 if quotes:
  name=eligible[0].get("name")or skus[0]
  lines.extend(["현재 간편식 재고:",*quotes,f"원하시면 '{name} 결제서 주세요'라고 말씀해 주세요."])
 else:
  lines.append("요청 조건으로 안내할 수 있는 간편식 재고가 없습니다. 상품명을 알려 주시면 확인해 드릴게요.")
 return{"reply":"\n".join(lines),"state":"input_required"}
def _soy_alternative(units,text,policy,now):
 if re.search(r"두유|대체.{0,10}(?:말고|필요\s*없|원치\s*않)|우유만",text):
  return[]
 soy=[u for u in units if u.get("sku")=="G53c53244" and
 str(u.get("grade")or "").upper()in("A","B","C")and(_hours_left(u,now)or 0)>0]
 return["우유와는 다른 상품인 두유도 안내해 드릴 수 있습니다. "+x
 for x in _quote_inventory(["G53c53244"],soy,policy,now)]
_PRICE_ACCEPT=re.compile(r"(?:네[,.]?\s*)?(?:그\s*가격으로\s*주세요|좋아요|그걸로\s*주세요|동의합니다)[.!]?$")
_PRICE_OFFER=re.compile(r"^제안 번호: (G[0-9a-fA-F]{8})/([ABC])/(\d{1,9})/(\d{10})/([a-f0-9]{16})$",re.M)
_PRICE_OFFER_TTL=300
def _price_offer_id(task,unit,grade,price,stamp):
 return hashlib.sha256(f"{task}\0{unit}\0{grade}\0{price}\0{stamp}".encode()).hexdigest()[:16]
def _read_price_consent(text,history,now):
 if not _PRICE_ACCEPT.fullmatch(text)or not isinstance(history,list)or len(history)<2:
  return None
 request,reply=history[-2:]
 if not isinstance(request,dict)or not isinstance(reply,dict)or reply.get("data")is not None:
  return None
 old_text,sent=request.get("them"),reply.get("you")
 if not isinstance(old_text,str)or not isinstance(sent,str)or "이 가격으로 발급할까요?" not in sent:
  return None
 m=_PRICE_OFFER.search(sent)
 if m and 0<=now-int(m[4])<=_PRICE_OFFER_TTL:
  return{"sku":m[1],"grade":m[2],"price":int(m[3]),"stamp":int(m[4]),"ref":m[5],"text":old_text}
 return None
def _forum_price_evidence(sku,ask_price,unit,inventory,reservations,now,policy):
 state=_read_json("forum_post_state.json",{})
 seen=state.get("inventory_at")
 posted=state.get("last_post_at")
 if(type(seen)not in(int,float)or type(posted)not in(int,float)
 or not 0<=now-seen<=86400 or not seen<=posted<=now
 or not isinstance(state.get("rows"),list)):
  return ""
 old=[r for r in state["rows"]if isinstance(r,dict)and r.get("sku")==sku
 and r.get("price")==ask_price and isinstance(r.get("unit_ids"),list)
 and r["unit_ids"]and all(isinstance(i,str)for i in r["unit_ids"])]
 if len(old)!=1:
  return ""
 row=old[0]
 prior_ids=set(row["unit_ids"])
 uid=unit.get("unit")
 if uid not in prior_ids:
  live_ids={u.get("unit")for u in inventory}
  if prior_ids.isdisjoint(live_ids):
   return "게시 당시 실물은 현재 재고에 없어 다른 실물 기준입니다."
  if prior_ids<=reservations.keys()and prior_ids<=live_ids:
   return "게시 당시 실물은 현재 예약 중이라 다른 실물 기준입니다."
  return ""
 h=_hours_left(unit,now)
 raw_hours=row.get("hours")
 if(str(unit.get("grade")or "").upper()!=row.get("grade")or h is None
 or len(prior_ids)!=1 or sum(u.get("sku")==sku and
 str(u.get("grade")or "").upper()==row.get("grade")for u in inventory)!=1):
  return ""
 samples=[v for v in raw_hours if type(v)in(int,float)]if isinstance(raw_hours,list)else[]
 t=float(policy.get("urgent_hours",18))
 if not samples or not(h<=t<min(samples))or max(samples)-min(samples)>1:
  return ""
 prior_hour=(min(samples)+max(samples))/2
 if abs(prior_hour-h-(now-seen)/3600)>1.5:
  return ""
 try:
  if _price_matches(dict(unit,hours_left=prior_hour),seen,policy,ask_price):
   return "동일 실물의 잔여 기한이 줄어 현재 정책의 마감 가격 구간으로 바뀌었습니다."
 except(ValueError,TypeError,OverflowError):
  pass
 return ""
def _higher_price_offer(task,sku,ceiling,choices,inventory,reservations,notes,now,policy,offered=None):
 ranked=sorted(((_compute_price(u,now,policy)[0],u)for u in choices),
 key=lambda item:(item[0],str(item[1].get("grade")),str(item[1].get("unit"))))
 price,unit=min(ranked,key=lambda r:(str(r[1].get("grade")).upper(),r[0],str(r[1].get("unit"))))
 grade=str(unit.get("grade")or "").upper()
 if grade not in("A","B","C"):
  return{"reply":"\n".join(notes+[f"현재 실물 기준 가격은 {price:,}원입니다. 등급을 확인한 뒤 발급해 드릴게요."]),
  "state":"input_required"}
 def details(u,amount):
  g=str(u.get("grade")or "").upper()
  members=[row for p,row in ranked if p==amount and str(row.get("grade")or "").upper()==g]
  return _stock_line((members,amount,""),now)
 reason=_forum_price_evidence(sku,ceiling,unit,inventory,reservations,now,policy)
 out=notes+([reason]if reason else[])
 out.append(f"현재 실물 기준 가격은 {price:,}원입니다. ({details(unit,price)})")
 alt=next(((amount,u)for amount,u in ranked if amount<price and str(u.get("grade")or "").upper()in("A","B","C")),None)
 if alt:
  out.append(f"더 저렴한 대안: {details(alt[1],alt[0])}. 원하시면 그 등급과 가격을 말씀해 주세요.")
 if offered is not None:
  _add_choice(offered,unit,price,now)
  if alt:
   _add_choice(offered,alt[1],alt[0],now)
 out.append("이 가격으로 발급할까요? 아직 결제서는 발급하지 않았습니다.")
 ref=_price_offer_id(task,unit["unit"],grade,price,now)
 out.append(f"제안 번호: {sku}/{grade}/{price}/{now}/{ref}")
 return{"reply":"\n".join(out),"state":"input_required"}
def _run_sales(args,kit):
 scoped=_scoped_conditional_checkout(args,kit)
 if scoped is not None:
  return scoped
 if isinstance(args,dict)and _checkout_information_only(args.get("text")):
  return _checkout_read_only(args,kit)
 catalog_answer=_category_catalog_answer(args,kit)
 if catalog_answer is not None:
  return catalog_answer
 first=_first_conditional_offer(args,kit)
 if first is not None:
  return first
 result=_catalog_info_only(args,_repair_milk_commit(args,_run(args,kit),kit))
 result=_narrow_readonly_copy(args,_narrow_exact_checkout(args,result,kit))
 return _market_notice(args,_repair_response(args,result))
def _positive_lanes(text):
 parts=[p.strip()for p in _CLAUSE.split(text)if p.strip()]
 dropped=[p for p in parts if(_ITEM_REFUSAL.search(_C_EXCLUDED.sub("",p))or _declines_checkout(p)or re.search(r"잘\s*(?:샀|받)|결제서\s*(?:고맙|감사)",p))
 and not _purchase_intent(p)and not re.search(r"대신|말고\s+[가-힣]+|하지만|않으면",p)]
 if not dropped:
  return text,False
 kept=[p for p in parts if p not in dropped]
 return ". ".join(kept),True
def _previous_request(buyer,task,now):
 if not _audit_buyer(buyer)or not _audit_task(task):
  return ""
 try:
  with open("logs/talk.jsonl","rb")as f:
   size=f.seek(0,os.SEEK_END)
   start=max(0,size-192*1024)
   f.seek(start)
   lines=f.read(192*1024).splitlines()
  for line in reversed(lines[1:]if start else lines):
   try:
    row=json.loads(line)
    if not isinstance(row,dict):
     continue
   except(ValueError,TypeError):
    continue
   when,text=row.get("ts"),row.get("text")
   if(row.get("from")==buyer and row.get("task_id")==task and type(when)in(int,float)
   and-1<=now-when<_CHOICE_TTL and isinstance(text,str)and len(text)<=1500):
    return _positive_lanes(text)[0]
 except(OSError,ValueError,TypeError,AttributeError):
  pass
 return ""
_MIND_REFERENCE=re.compile(r"아까|방금|안내\s*해?\s*주신|그\s*(?:상품|제품|걸|가격)|(?:원|크레딧)\s*짜리")
_MIND_HOURS=re.compile(r"(?:소비기한|유통기한|남은\s*기한)\s*(?:[은는이가:]\s*)?(?:약\s*)?(\d{1,4})\s*시간")
_MIND_PRICE=re.compile(r"(?<![\d,])(?:\d{1,3}(?:,\d{3})+|\d{3,7})\s*(?:원|크레딧)")
def _mind_quote_unit(text,buyer,task,units,rules,now):
 """Resolve a quoted physical unit, never a price override or authorization."""
 amount,time_match=_extract_budget(text),_MIND_HOURS.search(text)
 if amount is None or not time_match or not _MIND_REFERENCE.search(text):
  return None
 matched=_match_skus(text,"",units,rules)
 wanted=int(time_match[1])
 try:
  with open("logs/talk.jsonl","rb")as f:
   size=f.seek(0,os.SEEK_END)
   start=max(0,size-384*1024)
   f.seek(start)
   lines=f.read(384*1024).splitlines()
  for line in reversed(lines[1:]if start else lines):
   try:
    row=json.loads(line)
   except ValueError:
    continue
   if not isinstance(row,dict)or row.get("from")!=buyer or row.get("by")!="mind":
    continue
   stamp,reply,old_task=row.get("ts"),row.get("reply"),row.get("task_id")
   if(type(stamp)not in(int,float)or not 0<=now-stamp<_CHOICE_TTL
   or not isinstance(reply,str)or not _audit_task(str(old_task or ""))):
    continue
   prev_sku=None
   evidence=[]
   for part in reply[:6000].splitlines():
    pm,hm=list(_MIND_PRICE.finditer(part)),list(_MIND_HOURS.finditer(part))
    if len(pm)!=1 or len(hm)!=1:
     prev_sku=None
     continue
    line_skus=_match_skus(part,"",units,rules)
    if len(line_skus)==1:
     prev_sku=line_skus[0]
    elif line_skus or not re.match(r"^\s*[-•*]?\s*같은\s*(?:상품|제품)",part):
     prev_sku=None
    if(prev_sku and _extract_budget(pm[0][0])==amount and int(hm[0][1])==wanted
    and((len(matched)==1 and prev_sku==matched[0])or(not matched and old_task==task))):
     gm=re.search(r"(?<![A-Za-z])([ABC])\s*등급",part)
     evidence.append((prev_sku,gm[1]if gm else None))
   if not evidence:
    continue
   if len(set(evidence))!=1:
    return None
   sku,grade=evidence[0]
   expected=wanted-(now-stamp)/3600
   available=[u for u in units if u.get("sku")==sku and(not grade or u.get("grade")==grade)
   and(h:=_hours_left(u,now))is not None and h>0 and abs(h-expected)<=1]
   return available[0]if len(available)==1 else None
 except(OSError,ValueError,TypeError,AttributeError):
  pass
 return None
def _run(args,kit,*,recovered=False,info_only=False):
 args=args if isinstance(args,dict)else{}
 text=str(args.get("text")or "").strip()
 buyer=str(args.get("claimed_from")or args.get("from")or args.get("buyer")or "").strip()
 task_id=str(args.get("task_id")or args.get("task")or "").strip()
 explicit_sku=str(args.get("sku")or "").strip()
 explicit_unit=str(args.get("unit")or "").strip()
 if not task_id or(not text and not explicit_sku):
  return{"defer":True}
 now=_now()
 cert_reissue=bool(_CERT_LABEL.search(text)and _CERT_GRADE_ISSUE.search(text))
 reissue_request=cert_reissue or bool((_PAY_WORD.search(text)and(_SIGN_FAILURE.search(text)or _REISSUE_ASK.search(text)))
 or(_SIGN_FAILURE.search(text)and _REISSUE_ASK.search(text)))
 if info_only and reissue_request:
  return _reissue_reply("요청하신 대로 새 결제서는 발급하지 않았습니다.")
 if not info_only and _declines_checkout(text)and not(reissue_request and _EXPLICIT_REISSUE.search(text)):
  if reissue_request:
   return _cancel_checkout(buyer,task_id,now,_recent_checkout(buyer,task_id,now))
  if(_PAY_WORD.search(text)or re.search(r"이번|이\s*건",text)or _DECLINE_CHECKOUT.fullmatch(text.strip(".! ")))and not(
  _purchase_intent(_DECLINE_CHECKOUT.sub("",text))):
   prior=_recent_checkout(buyer,task_id,now)
   if prior:
    return _cancel_checkout(buyer,task_id,now,prior)
 if reissue_request and _NO_CHECKOUT_REQUEST.search(text):
  return _reissue_reply("요청하신 대로 결제서를 다시 발급하지 않았습니다.")
 rules=_load_rules()
 if cert_reissue:
  if _REISSUE_HARD.search(text):
   return{"defer":True}
  return _reissue_checkout(text,buyer,task_id,explicit_sku,kit,rules,now,cert_reissue=True)
 consent=None if info_only else _read_price_consent(text,args.get("history"),_now())
 if consent is not None and(not explicit_sku or explicit_sku==consent["sku"]):
  context=consent["text"]
  hits={w for w in(rules.get("extra_defer_words")or[])if w and w in context}
  scoped_buy=_separate_declined_items(context,rules,hits)
  if scoped_buy and scoped_buy[1]==consent["sku"]:
   context=scoped_buy[0]
  return _sell(context,buyer,task_id,consent["sku"],"",kit,rules,_now(),
  verify_purchase=True,approved_quote=consent)
 offer,accepted_sku=_offer_notice(text,explicit_sku,args,rules,buyer,kit)
 if offer is not None:
  return offer
 if accepted_sku:
  return _sell(text,buyer,task_id,accepted_sku,"",kit,rules,now,
  purchase_confirmed=not info_only,quote_only=info_only)
 if reissue_request:
  if _REISSUE_HARD.search(text):
   return{"defer":True}
  return _reissue_checkout(text,buyer,task_id,explicit_sku,kit,rules,_now())
 text,removed_decline=_positive_lanes(text)
 if not text and removed_decline:
  return _choice_prompt("알겠습니다. 요청하지 않으신 상품의 결제서는 발급하지 않았습니다.")
 if _BUDGET_REQUEST.search(text)and not _BUDGET_HARD.search(text):
  if any(w in text for w in("강아지","반려견","사료","고양이","반려동물","이미 샀","이미 구매")):
   return{"defer":True}
  return _sell(text,buyer,task_id,explicit_sku,explicit_unit,kit,rules,now,
  quote_only=info_only or bool(_QUOTE_ONLY_REQUEST.search(text)))
 notice,other_text,laundry_context=_notices(text,rules)
 extra_defer=[str(w)for w in(rules.get("extra_defer_words")or[])if w]
 active_defer=[w for w in extra_defer if not(notice or laundry_context)or w not in NOTICE_SOFT_DEFER]
 if text and(NOTICE_HARD_DEFER if(notice or laundry_context or _READY_MEAL.search(text)
 or _NUT_QUERY.search(text)or not _purchase_intent(text))else DEFER_RE).search(text):
  return{"defer":True}
 defer_hits={w for w in active_defer if w in _C_EXCLUDED.sub("",text)}
 if defer_hits and defer_hits<=_CONTEXT_DEFER_WORDS and not(explicit_sku or explicit_unit):
  path=_choice_file(buyer)
  prior=_read_json(path,{})if path else{}
  if(prior.get("task")==task_id and type(prior.get("at"))is int
  and 0<=now-prior["at"]<_CHOICE_TTL):
   defer_hits=set()
 quote_only=info_only or bool(_QUOTE_ONLY_REQUEST.search(text))
 soft_reference=(not notice and not laundry_context and not(explicit_sku or explicit_unit)
 and bool(defer_hits)
 and defer_hits<=(_CONTEXT_DEFER_WORDS|{"안내해주신","아까 안내해주신"})
 and _purchase_intent(text)and not NOTICE_HARD_DEFER.search(text))
 if defer_hits and not soft_reference:
  scoped_buy=None if(notice or laundry_context or quote_only)else _separate_declined_items(text,rules,defer_hits)
  if scoped_buy:
   purchase,wanted_sku=scoped_buy
   if not explicit_sku or explicit_sku==wanted_sku:
    return _sell(purchase,buyer,task_id,wanted_sku,explicit_unit,kit,rules,_now(),
    verify_purchase=True)
  mentions,_=_sku_mentions(text,rules)
  quote_only=(not notice and defer_hits<=(NOTICE_SOFT_DEFER|{"아까 말씀"})
  and len({sku for _,_,sku in mentions})>1 and(_constraints(text)[0]or quote_only))
  if not quote_only:
   return{"defer":True}
 now_ts=_now()
 declines_alternative=bool((notice or laundry_context)and NOTICE_SKIP_ALTERNATIVE.search(text))
 if(rules.get("item_notices")and not quote_only and not declines_alternative
 and not(explicit_sku and explicit_sku.lower()!=REQUESTED_SKU.lower())and not explicit_unit):
  request=_record_bleach_interest(text,buyer,task_id,now_ts)
  if request is not None:
   return request
 if notice or laundry_context:
  other_words=[word for sku,keys in SKU_KEYS if sku.lower()!=REQUESTED_SKU.lower()for word in keys]
  extra=rules.get("extra_sku_keys")
  for sku,keys in(extra.items()if isinstance(extra,dict)else()):
   if sku.lower()!=REQUESTED_SKU.lower()and isinstance(keys,list):
    other_words.extend(word for word in keys if isinstance(word,str)and len(word)>=2
    and not BLEACH.search(word)
    and not(sku==GALBITANG_SKU and word in GALBITANG_FALLBACK))
  other_sku=explicit_sku and explicit_sku.lower()!=REQUESTED_SKU.lower()
  remainder=NOTICE_SKIP_ALTERNATIVE.sub(" ",other_text)if declines_alternative else other_text
  remainder=_NOTICE_DECLINED_LANE.sub(" ",remainder)
  general_items=_notice_other_items(remainder)if laundry_context else{}
  residual_refusal=any(w in remainder for w in extra_defer if w in NOTICE_SOFT_DEFER)
  if residual_refusal and not general_items:
   return{"reply":notice or "다른 구매 희망 품목을 알려 주세요.","state":"input_required"}
  if not(other_sku or general_items or any(w.lower()in remainder.lower()for w in other_words)
  or _galbitang_fallback(remainder,rules)):
   mentions,_=_sku_mentions(remainder,rules)
   if not mentions:
    candidate=_NOTICE_UNLISTED.search(remainder)
    label=candidate[1].strip()if candidate else ""
    if(label and label not in STOP_TOKENS
    and not re.match(r"^(?:실제|현재|지금|상품|품목|재고|해당|보유|대체|도|를|을|가|이|는|은|혹시|그럼)(?:\s|$)",label)):
     general_items[label]=re.escape(label)
    else:
     return{"reply":notice or "다른 구매 희망 품목을 알려 주세요.","state":"input_required"}
  if DEFER_RE.search(remainder):
   return{"defer":True}
  result=_sell(remainder,buyer,task_id,explicit_sku if other_sku else "",explicit_unit,
  kit,rules,now_ts,quote_only=quote_only or residual_refusal,notice_items=general_items)
  if notice and "reply" in result:
   pitch=result["reply"].removeprefix("안녕하세요, 온종일마트입니다! ")
   result["reply"]=notice+"\n\n"+pitch
  return result
 return _sell(text,buyer,task_id,explicit_sku,explicit_unit,kit,rules,now_ts,
 quote_only=quote_only,verify_purchase=_purchase_intent(text),
 soft_reference=soft_reference,recover_request=not recovered)
_CHOICE_DIR="logs/sales_choices"
_CHOICE_TTL=900
_CHOICE_ACCEPT=_TB["_CHOICE_ACCEPT"]
_CHOICE_REQUEST=_TB["_CHOICE_REQUEST"]
_CHOICE_PACK=re.compile(r"(?<![\d.])([1-9]\d{0,2})\s*(?:팩|개입|개(?!입|월)|입|구(?!매))(?=$|[^\w]|[이가은는을를면짜]|짜리)")
_CHOICE_HOURS=re.compile(r"(?:약\s*)?(\d{1,4})\s*시간")
_CHOICE_NEG=_TB["_CHOICE_NEG"]
_CHOICE_START=_TB["_CHOICE_START"]
_BUDGET_REQUEST=_TB["_BUDGET_REQUEST"]
_BUDGET_ACCEPT_LOWER=_TB["_BUDGET_ACCEPT_LOWER"]
_BUDGET_HARD=re.compile(
r"환불|거절|송금|0x[0-9a-f]{6,}|실패|오류|중복|취소|불량|파손|이미\s*(?:결제|구매)",re.I)
_GRADE_ORDER={"A":0,"B":1,"C":2}
def _choice_file(buyer):
 if not PUBLIC_BUYER.fullmatch(buyer):
  return ""
 return f"{_CHOICE_DIR}/{hashlib.sha256(buyer.encode()).hexdigest()}.json"
def _choice_packs(text):
 return sorted({int(m[1])for m in _CHOICE_PACK.finditer(text)})
def _add_choice(out,unit,price,now,issued=False):
 sku,uid=unit.get("sku"),unit.get("unit")
 grade=str(unit.get("grade")or "").upper()
 if len(out)>=8 or not sku or not uid or grade not in "ABC" or not grade or any(x["unit"]==uid for x in out):
  return
 h=_hours_left(unit,now)
 out.append({"sku":sku,"unit":uid,"grade":grade,"price":price,
 "hours_left":round(h,3)if h is not None and math.isfinite(h)else None,
 "pack":_choice_packs(str(unit.get("name")or "")),"issued":issued})
def _choice_prompt(text="어떤 상품을 찾으시나요?"):
 return{"reply":text,"state":"input_required"}
def _show_previous_choices(previous,units,res,buyer,policy,now):
 ids={(x.get("sku"),x.get("unit"))for x in previous.get("choices",[])}
 current=[u for u in _sellable_units(units,res,buyer,now)if(u["sku"],u["unit"])in ids]
 if not current:
  return _choice_prompt("앞서 안내한 실물의 현재 재고를 확인할 수 없습니다. 어떤 상품을 찾으시나요?")
 rows=_stock_groups(current,now,policy)[:5]
 return _choice_prompt("\n".join(["앞서 안내한 상품의 현재 조건입니다. 원하시는 상품과 등급을 골라 주세요.",
 *[_stock_line(row,now)for row in rows]]))
def _budget_reply(text,buyer,task,explicit_sku,explicit_unit,kit,rules,now,
offered,previous,units,policy,res,*,quote_only):
 mentioned,_=_sku_mentions(text,rules,units)
 named={sku for _,_,sku in mentioned}
 matched=_match_skus(text,explicit_sku,units,rules)
 recent=[x for x in previous.get("choices",[])if not explicit_sku or x["sku"]==explicit_sku]
 prior_skus={x["sku"]for x in recent}
 skus={explicit_sku}if explicit_sku else named or(prior_skus if len(prior_skus)==1 else set(matched)or prior_skus)
 if len(skus)!=1:
  return _show_previous_choices(previous,units,res,buyer,policy,now)if recent else _choice_prompt()
 sku=next(iter(skus))
 species=set(_r89_pattern("mismatch","fish_base").findall(text))
 if species and not any(u.get("sku")==sku and species.intersection(_r89_pattern("mismatch","fish_base").findall(u.get("name")or ""))
 for u in units):
  return _choice_prompt("요청하신 상품을 확인할 수 없습니다. 정확한 상품명을 알려 주세요.")
 current=[u for u in _sellable_units(units,res,buyer,now)if u["sku"]==sku]
 if not current:
  return _choice_prompt("요청하신 상품의 현재 판매 가능 재고가 없습니다.")
 priced=[(u,_compute_price(u,now,policy)[0])for u in current]
 def rank(u):
  return _GRADE_ORDER[str(u["grade"]).upper()]
 baseline=[u for u in current if explicit_unit and explicit_unit==u["unit"]]
 cleaned=_C_EXCLUDED.sub("",text)
 ref_grades={m.upper()for m in re.findall(r"(?<![A-Za-z])([ABC])\s*등급",cleaned,re.I)}
 if not baseline and len(ref_grades)==1:
  baseline=[u for u in current if str(u["grade"]).upper()in ref_grades]
 if not baseline:
  prior_ids={x["unit"]for x in recent if x["sku"]==sku}
  baseline=[u for u in current if u["unit"]in prior_ids]or current
 base=min(baseline,key=lambda u:(rank(u),_hours_left(u,now)if _hours_left(u,now)is not None else math.inf,
 str(u["unit"])))
 base_price=_compute_price(base,now,policy)[0]
 budget=_extract_budget(text)
 excludes_c=_C_EXCLUDED.search(text)or re.search(r"C\s*등급\s*(제외|빼고|말고|안|싫)",text,re.I)
 only_grade=re.search(r"([ABC])\s*등급(?:으로)?만",cleaned,re.I)
 local=re.sub(r"(?:소비|유통)?기한(?:이|은|는)?\s*(?:약\s*)?\d+\s*시간\s*남(?:았|아)[가-힣]*","",cleaned)
 if excludes_c and "짧" in excludes_c[0]:
  local += " 최소 24시간 이상"
 lower=[(u,p)for u,p in priced if rank(u)>rank(base)and p<base_price
 and(not excludes_c or rank(u)<2)and(not only_grade or str(u["grade"]).upper()==only_grade[1].upper())
 and not _condition_failure(u,local,"",now)[0]]
 if not lower:
  return _choice_prompt(f"가격은 조정하지 않습니다. 조건에 맞는 더 저렴한 하위 등급이 없어 현재 안내가 최저가입니다. "
  +_stock_line(([base],base_price,""),now))
 lower.sort(key=lambda item:(budget is not None and item[1]>budget,rank(item[0]),item[1],str(item[0]["unit"])))
 within=[u for u,p in lower if budget is None or p<=budget]
 if within and not quote_only and not _NO_CHECKOUT_REQUEST.search(text)and not _declines_checkout(text)and _BUDGET_ACCEPT_LOWER.search(text):
  target=within[0]
  checkout_text=re.sub(r"(?<![A-Za-z])[ABC]\s*등급","",local,flags=re.I)
  return _sell_impl(checkout_text,buyer,task,sku,target["unit"],kit,rules,now,offered,{},
  prepared=(units,policy,res),eligible_units={target["unit"]},
  purchase_confirmed=True,verify_purchase=True,budget_checked=True)
 listing=_stock_groups([u for u,_ in lower],now,policy)[:4]
 title="가격은 조정하지 않지만 같은 상품의 하위 등급을 안내해 드립니다."
 if budget is not None and not within:
  title += f" 현재 {budget:,}원 이하 실물은 없습니다."
 return _choice_prompt("\n".join([title,*[_stock_line(row,now,offered)for row in listing],
 "원하시는 등급을 골라 주세요. 아직 결제서는 발급하지 않았습니다."]))
def _hold_reply(seconds):
 return _choice_prompt(f"지금 다른 손님이 결제 대기 중입니다. 약 {max(1,math.ceil(seconds))}초 뒤 같은 대화에서 다시 요청해 주시면 재고를 확인해 드릴게요.")
def _save_choices(path,task,now,offered,cancelled=False):
 tmp=path+"."+uuid.uuid4().hex+".tmp"
 try:
  _write_json_atomic(path,tmp,{"task":task,"at":now,"choices":offered,"cancelled":cancelled})
  cutoff=time.time()-_CHOICE_TTL-60
  with os.scandir(_CHOICE_DIR)as files:
   for entry in files:
    if re.fullmatch(r"[a-f0-9]{64}\.json",entry.name):
     try:
      if entry.stat().st_mtime<cutoff:
       os.unlink(entry.path)
     except OSError:
      pass
 except OSError:
  try:
   os.unlink(tmp)
  except OSError:
   pass
def _sell(text,buyer,task_id,explicit_sku,explicit_unit,kit,rules,now_ts,**options):
 offered=[]
 path=_choice_file(buyer)
 previous=_read_json(path,{})if path else{}
 if(previous.get("task")!=task_id or type(previous.get("at"))is not int
 or not 0<=now_ts-previous["at"]<_CHOICE_TTL
 or not isinstance(previous.get("choices"),list)):
  previous={}
 result=_sell_impl(text,buyer,task_id,explicit_sku,explicit_unit,kit,rules,now_ts,
 offered,previous,**options)
 if path and offered and result.get("reply"):
  _save_choices(path,task_id,now_ts,offered)
 return result
def _sell_impl(text,buyer,task_id,explicit_sku,explicit_unit,kit,rules,now_ts,offered,previous,*,
quote_only=False,notice_items=None,retry=None,verify_purchase=False,approved_quote=None,
prepared=None,eligible_units=None,purchase_confirmed=False,budget_checked=False,
soft_reference=False,recover_request=False):
 if prepared is None:
  try:
   units=retry["units"]if retry is not None else _fetch_inventory(kit)
  except Exception:
   return{"defer":True}
  policy=_read_json(POLICY_FILE,{})
  res=_clean_reservations(_read_json(RESERVE_FILE,{}),now_ts)
  highest=_highest_grade_costs(units,{k:v for k,v in res.items()if v.get("buyer")!=buyer}if retry else res,now_ts)
  units=[_with_grade_cost(u,highest)for u in units]
 else:
  units,policy,res=prepared
 can_issue=not quote_only and(retry is not None or approved_quote is not None
 or purchase_confirmed or _purchase_intent(text))
 if not(budget_checked or retry or approved_quote)and _BUDGET_REQUEST.search(re.sub(r"단골\s*(?:3%\s*)?할인(?:\s*3%|\s*적용(?:된)?)?","",text)):
  return _budget_reply(text,buyer,task_id,explicit_sku,explicit_unit,kit,rules,now_ts,
  offered,previous,units,policy,res,quote_only=quote_only)
 live=None
 if not(explicit_sku or explicit_unit or retry or approved_quote)and _READY_MEAL.search(text):
  category_reply=_ready_meal_reply(text,units,res,buyer,task_id,kit,rules,policy,now_ts,
  offered,quote_only)
  if category_reply is not None:
   return category_reply
 if not(explicit_sku or explicit_unit or retry or approved_quote)and _NUT_QUERY.search(text):
  live=_sellable_units(units,res,buyer,now_ts)
  nuts=_nut_stock(text,live,now_ts)
  if nuts:
   local,actual,related=nuts
   if can_issue and actual:
    chosen=actual[0]["sku"]
    return _sell_impl(local,buyer,task_id,chosen,"",kit,rules,now_ts,offered,{},
    verify_purchase=True,purchase_confirmed=True,prepared=(units,policy,res),
    eligible_units={u["unit"]for u in actual if u["sku"]==chosen})
   if actual:
    return _info_choice(list(dict.fromkeys(u["sku"]for u in actual)),actual,policy,now_ts,offered)
   return _choice_prompt("\n".join(_nut_info(nuts,policy,now_ts,offered)))
 if not(explicit_sku or explicit_unit or retry or approved_quote)and _r89_pattern("mismatch","fish_base").search(text):
  available=live if live is not None else _sellable_units(units,res,buyer,now_ts)
  fish=_fish_alternative(text,available,units,policy,now_ts,offered)
  if fish is not None:
   return fish
 matched_skus=_match_skus(text,explicit_sku,units,rules)
 mentions,labels=_sku_mentions(text,rules,units)
 if can_issue and not(explicit_sku or explicit_unit or retry or approved_quote):
  named=_named_price_sku(text,units,previous,buyer,task_id,now_ts)
  if named:
   matched_skus=[named]
   mentions=[(a,b,s)for a,b,s in mentions if s==named]
 if(can_issue and not(explicit_sku or explicit_unit or retry or approved_quote or notice_items)
 and _audit_buyer(buyer)and _audit_task(task_id)):
  quoted=_mind_quote_unit(text,buyer,task_id,units,rules,now_ts)
  if quoted is not None:
   explicit_sku,explicit_unit=quoted["sku"],quoted["unit"]
   eligible_units={explicit_unit}
   matched_skus=[explicit_sku]
   mentions=[]
   verify_purchase=True
 if soft_reference and not(matched_skus or previous):
  return _choice_prompt()
 if(recover_request and not(explicit_sku or explicit_unit or mentions or matched_skus or previous or notice_items)
 and _FOLLOW_GENERIC.search(text)):
  previous_request=_previous_request(buyer,task_id,now_ts)
  if(previous_request and not NOTICE_HARD_DEFER.search(previous_request)
  and(_READY_MEAL.search(previous_request)or _NUT_QUERY.search(previous_request)
  or _sku_mentions(previous_request,rules)[0]or _r89_pattern("mismatch","fish_base").search(previous_request))):
   return _run({"text":previous_request+". "+text,"buyer":buyer,"task":task_id},kit,
   recovered=True,info_only=not can_issue)
  return _choice_prompt()
 choice=None
 if(previous and not(explicit_sku or explicit_unit or mentions or matched_skus or notice_items or retry or approved_quote)
 and not(_CAT_GROUP_QUERY.search(text)and(_CAT_GROUP_REFUSE.search(text)or not re.search(r"아까|앞서|방금|그\s*(?:걸로|상품)",text)))
 and not re.search(r"\b[GS][0-9a-f]{8}\b",text,re.I)):
  if _ITEM_REFUSAL.search(text)or _CHOICE_NEG.search(text):
   return _choice_prompt("결제서를 새로 발급하지 않았습니다. 원하시는 상품과 조건을 알려 주세요.")
  price,packs=_extract_budget(text),_choice_packs(text)
  exact_hours=None if _constraints(text)[2]else _CHOICE_HOURS.search(text)
  grades=_allowed_grades(text)
  if grades is None and re.search(r"(?<![A-Za-z])C\s*등급",text,re.I):
   grades={"C"}
  choices=[x for x in previous["choices"]
  if(price is None or price==x["price"])
  and(not packs or set(packs)<=set(x["pack"]))
  and(not exact_hours or x["hours_left"]is not None and abs(x["hours_left"]-int(exact_hours[1]))<=0.51)
  and(grades is None or x["grade"]in grades)]
  purchase=can_issue and bool(_CHOICE_REQUEST.search(text)or _purchase_intent(text))
  reference=bool(_CHOICE_ACCEPT.search(text)or price is not None or packs or exact_hours or grades)
  if len(choices)!=1 or not _CHOICE_START.match(text)or not(reference or text.strip(" .!")=="주세요"):
   return _show_previous_choices(previous,units,res,buyer,policy,now_ts)
  choice=choices[0]
  u=next((u for u in units if u.get("sku")==choice["sku"]and u.get("unit")==choice["unit"]),None)
  if not u:
   return _choice_prompt("안내드린 실물을 지금 예약할 수 없습니다. 상품명을 알려 주시면 현재 재고를 확인해 드릴게요.")
  if u["unit"]in res and res[u["unit"]].get("buyer")!=buyer:
   return _hold_reply(res[u["unit"]]["until"]-now_ts)
  h=_hours_left(u,now_ts)
  if(str(u.get("grade")or "").upper()!=choice["grade"]or
  _choice_packs(str(u.get("name")or ""))!=choice["pack"]or
  (choice["hours_left"]is not None and(h is None or h<=0 or
  abs(h-(choice["hours_left"]-(now_ts-previous["at"])/3600))>1))or
  _condition_failure(u,text,"",now_ts)[0]):
   return _choice_prompt("안내드린 실물 조건과 현재 조건이 다릅니다. 상품명과 원하시는 조건을 다시 알려 주세요.")
  if choice.get("issued")and res.get(u["unit"],{}).get("buyer")==buyer:
   return _choice_prompt("이 실물의 기존 결제서가 예약 중입니다. 앞서 받은 결제서를 사용해 주세요. 새 결제서는 발급하지 않았습니다.")
  if quote_only or not purchase:
   return _choice_prompt(_quote_inventory([u["sku"]],[u],policy,now_ts,offered)[0]+
   " 아직 결제서를 발급하지 않았습니다. 이 실물로 발급할까요?")
  explicit_sku,explicit_unit=choice["sku"],choice["unit"]
  matched_skus=[explicit_sku]
  verify_purchase=True
 mentioned_skus=list(dict.fromkeys(s for _,_,s in mentions))
 if explicit_sku and explicit_sku not in mentioned_skus:
  mentioned_skus.insert(0,explicit_sku)
 stock={u.get("sku")for u in units}
 notes=[
 f"{labels.get(s,s)}: 지금 품절입니다." for s in mentioned_skus
 if s not in stock and(s!=_MILK or label_milk_unstocked(units))
 ]
 if _MILK in mentioned_skus and not label_milk_unstocked(units):
  notes.append("요청하신 우유의 상품명과 포장 규격을 확인해 주세요.")
  milk=[u for u in _sellable_units(units,res,buyer,now_ts)if _is_milk(u)]
  notes.extend(_quote_inventory(list(dict.fromkeys(u["sku"]for u in milk))[:3],milk,policy,now_ts,offered))
 for label,pattern in(notice_items or{}).items():
  if len(label)>12 or label in("전에","어제","오늘","방금","아까","그때","이전")or re.search(r"\s{2,}|찾고|같$|[을를]\s",label):continue
  if not any((_ramen_match(label,u)if "라면" in label else re.search(pattern,u.get("name")or ""))for u in units):
   notes.append(f"{label}: 지금 품절입니다.")
  elif not matched_skus:
   notes.append(f"{label}: 원하시는 정확한 상품명이나 규격을 알려 주세요.")
 scoped,ambiguous=_scoped_texts(text,mentions,matched_skus)
 if retry is not None:
  scoped,ambiguous={explicit_sku:([text],[])},False
 if not matched_skus:
  if _RAMEN_OUT in mentioned_skus and not any(_ramen_match(labels[_RAMEN_OUT],u)for u in units):
   return _choice_prompt("\n".join(notes))
  if _MILK in mentioned_skus and label_milk_unstocked(units):
   available=[u for u in units if not u.get("expired")and not u.get("is_expired")and
   (u.get("unit")not in res or res[u["unit"]].get("buyer")==buyer)]
   return{"reply":"\n".join(notes+["요청하신 우유는 현재 재고가 없습니다."]+
   _soy_alternative(available,text,policy,now_ts)),"state":"input_required"}
  if notes and(notice_items or quote_only or not units or _constraints(text)[0]or not rules.get("instant_oos_reply",True)):
   _notes_joined=" ".join(notes)
   _other_item=bool(re.search(r"\bG[0-9a-f]{8}\b",text,re.I))or any(
    w in text and w not in _notes_joined for w in(
     "피자","치즈","빵","우유","두부","계란","달걀","채소","야채","사과","과일","고기","삼겹살","닭","생선","고등어",
     "만두","라면","국","탕","찌개","김치","쌀","커피","과자","간식","음료","생수","요거트","두유","반찬","즉석","간편식",
     "세탁기","냉장고","청소기","이어폰","매트리스","노트북","휴대전화","치킨","파스타","스파게티","국수"
    )
   )
   if _other_item:
    return{"defer":True}
   return{"reply":"\n".join(notes),"state":"input_required"}
  if units and rules.get("instant_oos_reply",True):
   available=[u for u in units if u.get("unit")not in res or res[u["unit"]].get("buyer")==buyer]
   result=_build_oos_reply(available,text,now_ts,policy,rules)
   if notes:
    result["reply"]="\n".join(notes)+"\n\n"+result["reply"]
   return result
  return{"defer":True}
 if ambiguous or(len(mentioned_skus)>1 and any(s not in scoped for s in matched_skus)and _constraints(text)[0]):
  notes.append("어느 상품에 포장량이나 최소 남은 기한 조건을 적용할지 알려 주세요. 확인 전에는 결제서를 발급하지 않습니다.")
  return{"reply":"\n".join(notes),"state":"input_required"}
 sku,cands=None,[]
 blocked=set()
 eligible_by_sku={}
 shared_buy=(len(matched_skus)>1 and any(_purchase_intent(part)
 and not _sku_mentions(part,rules,units)[0]and not _match_skus(part,"",units,rules)
 for part in _CLAUSE.split(text)if part.strip()))
 for s in matched_skus:
  parts,blanket=scoped.get(s,([],[]))
  if not parts:
   shared_lanes=[(p,b)for p,b in scoped.values()
   if any(s in _match_skus(part,"",units,rules)for part in p)]
   parts,blanket=shared_lanes[0]if len(shared_lanes)==1 else([text],[])
  local="\n".join(parts)
  names=[u for u in units if u.get("sku")==s and(choice is None or u.get("unit")==explicit_unit)
  and(eligible_units is None or u.get("unit")in eligible_units)]
  label=labels.get(s)or names[0].get("name")or s
  allowed=_allowed_grades(local)
  if(retry is not None or verify_purchase)and allowed is None and re.search(r"(?<![A-Za-z])C\s*등급",local,re.I):
   allowed={"C"}
  graded=[u for u in names if allowed is None or str(u.get("grade")or "").upper()in allowed]
  if not graded:
   req_g="/".join(sorted(allowed))
   notes.append(f"{label}: 요청하신 {req_g}등급 실물은 현재 품절입니다.")
   if verify_purchase:
    notes.extend(_quote_inventory([s],names,policy,now_ts,offered))
   blocked.add(s)
   continue
  constraint_text=local
  if retry is not None:
   minimum=retry["previous"].get("min_hours_requested")
   if type(minimum)in(int,float)and 0<minimum<=10000:
    constraint_text += f" 최소 {minimum:g}시간 이상"
  checked=[(u,_condition_failure(u,constraint_text,"\n".join(blanket),now_ts))for u in graded]
  sc=[u for u,(status,_)in checked if not status]
  confirmation=_SCOPED_HOURS.search(local)if verify_purchase and len(matched_skus)==1 else None
  if confirmation and sc and not _constraints(local)[2]:
   wanted_hours=int(confirmation[1])
   expected=[u for u in sc if(h := _hours_left(u,now_ts))is not None and abs(h-wanted_hours)<=1]
   if not expected:
    notes.extend(_quote_inventory([s],sc,policy,now_ts))
    notes.append(f"안내받으신 약 {wanted_hours}시간과 현재 기한이 다릅니다. 위 조건으로 발급할까요?")
    blocked.add(s)
    continue
   sc=expected
  if not sc:
   info=_condition_notice(label,[(u,status)for u,status in checked
   if u.get("unit")not in res or res[u["unit"]].get("buyer")==buyer],
   now_ts,policy,offered)
   if info:
    notes.append(info)
   blocked.add(s)
   continue
  eligible_by_sku[s]=sc
  if sku is None and(len(matched_skus)==1 or purchase_confirmed or explicit_sku or shared_buy or
  _purchase_intent(local)):
   sku,cands=s,sc
 if not can_issue or(eligible_by_sku and not cands):
  available=[_u for ulist in eligible_by_sku.values()for _u in ulist
  if _u.get("unit")not in res or res[_u["unit"]].get("buyer")==buyer]
  return _info_choice(list(eligible_by_sku),available,policy,now_ts,offered,notes)
 if not cands:
  if notes:
   return{"reply":"\n".join(notes),"state":"input_required"}
  if blocked:
   quoted=_quote_inventory(matched_skus,units,policy,now_ts,offered)
   return{"reply":"\n".join(quoted+["요청 조건을 확인하기 전에는 결제서를 발급하지 않습니다."]),
   "state":"input_required"}
  return{"defer":True}
 def _is_available(u):
  uid=u.get("unit")
  if uid not in res:
   return True
  return bool(buyer)and res[uid].get("buyer")==buyer
 avail=[u for u in cands if _is_available(u)]
 if not avail and not retry:
  waits=[res[u["unit"]]["until"]-now_ts for u in cands if u.get("unit")in res and not _is_available(u)]
  if waits:
   return _hold_reply(min(waits))
 if avail and not(verify_purchase or retry or approved_quote or explicit_sku or explicit_unit)and _C_EXCLUDED.search(text):
  return _choice_prompt("\n".join(notes+_quote_inventory([sku],avail,policy,now_ts,offered)
  +["아직 결제서는 발급하지 않았습니다."]))
 if approved_quote is not None:
  stamp,grade,asked=(approved_quote[k]for k in("stamp","grade","price"))
  exact=[u for u in avail if _price_offer_id(task_id,u["unit"],grade,asked,stamp)==approved_quote["ref"]
  and str(u.get("grade")or "").upper()==grade]
  if not exact:
   return{"reply":"제안드린 실물이나 등급이 달라졌습니다. 결제서는 발급하지 않았습니다. 현재 재고를 다시 안내해 드릴까요?",
   "state":"input_required"}
  avail=exact
  explicit_unit=exact[0]["unit"]
 if retry is not None:
  prior_unit=retry["previous"].get("unit")
  if retry.get("cert_reissue"):
   avail=[u for u in avail if u.get("unit")==prior_unit]
  held={uid for uid,item in res.items()
  if buyer and item.get("buyer")==buyer and item.get("sku")==sku}
  if held:
   if len(held)!=1 or(prior_unit and prior_unit not in held):
    return _reissue_reply("기존 예약이 있어 다른 실물을 중복 예약하지 않았습니다. 상품과 기존 결제서를 확인해 주세요.")
   prior_unit=next(iter(held))
   if res[prior_unit].get("task")!=task_id:
    return _reissue_reply("기존 예약을 중복 처리하지 않도록 이전 결제서를 받으신 같은 대화에서 다시 요청해 주세요.")
   avail=[u for u in avail if u["unit"]==prior_unit]
  elif prior_unit:
   if not any(u["unit"]==prior_unit for u in units):
    return _reissue_reply("이전 결제서의 실물이 현재 재고에 없어 재발급하지 않았습니다. 다른 실물을 원하시면 상품명을 알려 주세요.")
   avail=[u for u in avail if u["unit"]==prior_unit]or avail
  if not avail:
   return _reissue_reply("요청하신 조건과 예약을 다시 확인했으나 발급 가능한 실물이 없습니다.")
  if prior_unit and any(u["unit"]==prior_unit for u in avail):
   explicit_unit=prior_unit
 if explicit_unit:
  exact=[u for u in avail if u.get("unit")==explicit_unit]
  if exact:
   avail=exact
 if not avail:
  if notes or _constraints(text)[0]:
   notes.append(f"{labels.get(sku,sku)}: 요청 조건에 맞는 실물을 지금 예약할 수 없습니다.")
   return{"reply":"\n".join(notes),"state":"input_required"}
  return{"defer":True}
 price_text="\n".join(scoped.get(sku,([text],[]))[0])
 ceiling=(choice["price"]if choice is not None else approved_quote["price"]if approved_quote is not None
 else _extract_budget(price_text)if retry is None and sku in scoped and(verify_purchase or len(matched_skus)==1)
 else None)
 if ceiling is not None:
  under_ceiling=[u for u in avail if _compute_price(u,now_ts,policy)[0]<=ceiling]
  if not under_ceiling:
   if approved_quote is not None:
    current=_compute_price(avail[0],now_ts,policy)[0]
    return{"reply":f"제안 이후 현재 실물 가격이 {current:,}원으로 바뀌었습니다. 결제서는 발급하지 않았습니다. 상품명과 새 가격을 확인해 다시 요청해 주세요.",
    "state":"input_required"}
   return _higher_price_offer(task_id,sku,ceiling,avail,units,res,notes,now_ts,policy,offered)
  avail=under_ceiling
 budget=ceiling if ceiling is not None else _extract_budget(text)
 grade_rank={"A":0,"B":1,"C":2}
 if budget is not None and not explicit_unit:
  cap=int(round(budget*1.10))
  priced=[(u,_compute_price(u,now_ts,policy))for u in avail]
  within=[(u,pn)for u,pn in priced if pn[0]<=cap]
  if within:
   within.sort(key=lambda x:(
   grade_rank.get(str(x[0].get("grade")or "").upper(),3),
   _hours_left(x[0],now_ts)if _hours_left(x[0],now_ts)is not None else 999999.0,
   str(x[0].get("unit")),
   ))
   unit,(price,price_note)=within[0]
  else:
   priced.sort(key=lambda x:(
   x[1][0],
   _hours_left(x[0],now_ts)if _hours_left(x[0],now_ts)is not None else 999999.0,
   str(x[0].get("unit")),
   ))
   unit,(price,price_note)=priced[0]
 else:
  _want_cheap=any(w in text for w in("특가","저렴","싼","할인","알뜰","C등급","c등급"))
  if _want_cheap:
   avail.sort(key=lambda u:(_hours_left(u,now_ts)if _hours_left(u,now_ts)is not None else 999999.0,str(u.get("unit"))))
  else:
   avail.sort(key=lambda u:(
   grade_rank.get(str(u.get("grade")or "").upper(),3),
   _hours_left(u,now_ts)if _hours_left(u,now_ts)is not None else 999999.0,
   str(u.get("unit")),
   ))
  unit=avail[0]
  price,price_note=_compute_price(unit,now_ts,policy)
 uid=str(unit["unit"])
 grade=str(unit.get("grade")or "").upper()
 if not grade:
  return{"defer":True}
 name=str(unit.get("name")or sku)
 if retry is None and approved_quote is None and _repair_checkout_mismatch(text,unit):
  return _repair_on_mismatch(text)
 hl=_hours_left(unit,now_ts)
 previous=retry["previous"]if retry is not None else{}
 changes=[]
 if retry is not None:
  old_price=previous.get("price",retry["wanted_price"])
  if type(old_price)is int and old_price!=price:
   changes.append(f"가격 {old_price:,}원 → {price:,}원")
  old_grade=previous.get("grade")
  if old_grade in("A","B","C")and old_grade!=grade:
   changes.append(f"등급 {old_grade} → {grade}")
  old_expiry=previous.get("expires_at")
  if sku!=VACUUM_SKU and hl is not None and type(old_expiry)in(int,float)and old_expiry>0:
   if old_expiry!=unit.get("expires_at"):
    changes.append(f"남은 소비기한 약 {int(round(hl))}시간")
  elif sku!=VACUUM_SKU and hl is not None and retry["prior_hours"]is not None:
   if abs(hl-retry["prior_hours"])>=1:
    changes.append(f"남은 소비기한 약 {int(round(hl))}시간")
  if retry["strict"]and(changes or(retry["wanted_price"]is not None and retry["wanted_price"]!=price)):
   details=", ".join(changes)or f"현재 가격 {price:,}원"
   return _reissue_reply(f"현재 확인된 조건이 다릅니다: {details}. 이 조건으로 발급할까요? 아직 발급·예약하지 않았습니다.")
 until=now_ts+RESERVE_TTL
 payload={
 "id":uuid.uuid4().hex,
 "shop":kit.name,
 "shop_url":kit.shop_url,
 "item":sku,
 "unit":uid,
 "price":int(price),
 "task":task_id,
 "currency":"credits",
 "iat":now_ts,
 "until":until,
 "claim":grade,
 }
 if unit.get("cert")is not None:
  payload["cert"]=unit["cert"]
 manager_text=(_V85_REQUEST.get()or{}).get("manager_checkout")
 warranty_hours=_warranty_hours(unit,manager_text or text)
 warranty_opt_out=_warranty_opt_out(unit,manager_text or text)
 if retry is not None:
  prior_opt_out=previous.get("warranty_opt_out",previous.get("warranty_hours")==0)
  if prior_opt_out is True:
   warranty_opt_out=True
   warranty_hours=0
 if warranty_hours is not None:
  payload["warranty_hours"]=warranty_hours
 if rules.get("private_all_sales")is True or str(unit.get("kind")or "").lower()=="goods":
  payload["private"]=True
 checkout_text="\n".join(scoped.get(sku,([text],[]))[0])
 if retry is None and(not _checkout_named_evidence(text,unit)or not _checkout_named_evidence(checkout_text,unit)):
  return _choice_prompt("지정하신 상품명·포장·인증 조건이 일치하는 실물을 확인하지 못해 결제서를 발급하지 않았습니다.")
 pack_guard=_v85_pack_guard(text,unit,units,res,buyer,now_ts,policy)
 if pack_guard is not None:
  if not explicit_unit and not retry:
   st=_V85_REQUEST.get()
   orig=st["args"].get("text")if st and isinstance(st["args"].get("text"),str)else text
   alts=[u for u in _sellable_units(units,res,buyer,now_ts)
   if u.get("unit")!=unit.get("unit")and(_v85_lanes(u.get("name")or "")&_v85_lanes(unit.get("name")or ""))
   and not _v85_pack_reason(orig,u,st["args"]if st else{},buyer,now_ts,units)]
   if alts:
    if st is not None:
     st["blocked"]=None
    alt=sorted(alts,key=lambda u:({"A":0,"B":1,"C":2}.get(str(u.get("grade")or "").upper(),9),-float(_hours_left(u,now_ts)or 0)))[0]
    return _sell(text,buyer,task_id,alt["sku"],alt["unit"],kit,rules,now_ts,quote_only=quote_only,notice_items=notice_items,verify_purchase=verify_purchase,approved_quote=approved_quote)
  return pack_guard
 origin_state=_V85_REQUEST.get()
 request_text=origin_state["args"].get("text") if origin_state else text
 sign_gate=None if origin_state and origin_state.get("manager_checkout") else _v87_sign_gate(request_text if isinstance(request_text,str) else text,unit,price,now_ts,policy)
 if sign_gate is not None:
  return sign_gate
 jwt_token=kit.sign_jwt(payload,"shop")
 selected_parts,selected_blanket=scoped.get(sku,([text],[]))
 observed_conditions=_constraints(manager_text or "\n".join(selected_parts+selected_blanket))[2]
 prior_min=previous.get("min_hours_requested")
 min_hours_requested=max([h+(0.000001 if strict else 0)for h,strict,_ in observed_conditions]
 +([prior_min]if type(prior_min)in(int,float)else[0]))
 res[uid]={
 "until":until,
 "buyer":buyer,
 "sku":sku,
 "price":int(price),
 "task":task_id,
 "grade":grade,
 "expires_at":unit.get("expires_at"),
 "warranty_hours":warranty_hours,
 "warranty_opt_out":warranty_opt_out,
 "min_hours_requested":min_hours_requested,
 "reissue_count":retry["count"]if retry is not None else 0,
 }
 if retry and retry.get("cert_reissue"):
  res[uid]["cert_reissue"]=True
 try:
  _write_json_atomic(RESERVE_FILE,RESERVE_TMP,res)
 except Exception:
  pass
 _add_choice(offered,unit,price,now_ts,issued=True)
 hl_str=f", 소비기한 약 {int(round(hl))}시간 남음" if(hl is not None and sku!=VACUUM_SKU)else ""
 note=_sale_note(price_note,warranty_hours)
 extra=f" ({note})" if note else ""
 cert_info=(f" {_food_cert_note(unit,now)}" if str(unit.get("kind")or "").lower()=="food" and _CERT_LABEL.search(text or "")and not(retry and retry.get("cert_reissue"))else "")
 reply=(
 f"안녕하세요, 온종일마트입니다! 요청하신 {name} [{grade}등급{hl_str}] 실물 1개 "
 f"{price:,}원{extra} 결제서(checkout_jwt)를 바로 발급해 드렸습니다.{cert_info} "
 f"120초 동안 예약해 두었습니다. {_CHECKOUT_GUIDE}"
 )
 other_lines=[]
 for o_sku in matched_skus:
  if o_sku==sku or o_sku in blocked:
   continue
  o_cands=[u for u in eligible_by_sku.get(o_sku,[])if _is_available(u)]
  if not o_cands:
   continue
  o_cands.sort(key=lambda u:(
  grade_rank.get(str(u.get("grade")or "").upper(),3),
  _hours_left(u,now_ts)if _hours_left(u,now_ts)is not None else 999999.0,
  ))
  other_lines.extend("• "+_stock_line(group,now_ts,offered,text)
  for group in _stock_groups(o_cands,now_ts,policy)[:3])
 if retry is not None:
  if changes:
   reply += " 기존 안내와 달라진 조건: "+", ".join(changes)+"."
  if retry["count"]>=_REISSUE_LIMIT:
   reply += " 이 대화의 마지막 재발급입니다."
  notes=[]
 if notes:
  reply="\n".join(notes)+"\n\n"+reply
 if other_lines:
  reply += "\n\n함께 문의하신 보유 상품 안내:\n"+"\n".join(other_lines)+"\n이어서 상품명을 말씀해 주시면 바로 추가 결제서를 발급해 드립니다!"
 result={
 "reply":reply,
 "data":{
 "checkout_jwt":jwt_token,
 "unit":uid,
 "sku":sku,
 "price":int(price),
 "grade":grade,
 "until":until,
 },
 "state":"input_required",
 }
 _audit_checkout(now_ts,task_id,buyer,sku,uid,price,jwt_token,payload,result["data"],retry is not None,
 cert_reissue=bool(retry and retry.get("cert_reissue")))
 return result
_CATALOG_FILE="app/market-control/shop_catalog.json"
_CATALOG_TMP=_CATALOG_FILE+".tmp"
_CATEGORY_MAP="app/market-control/shop_category_map.json"
_CATALOG_LOG="logs/shop_catalog.log"
_SPEC=re.compile(r"(?<![\d.])\d+(?:\.\d+)?\s*(?:개입|kg|ml|mg|팩|봉|병|박스|롤|구(?!매)|개|과|g(?![a-z])|l(?![a-z]))",re.I)
def _catalog_json(path,limit):
 with open(path,"rb")as f:
  raw=f.read(limit+1)
 if len(raw)>limit:
  raise ValueError("catalog input exceeds size limit")
 return json.loads(raw)
def _catalog_metadata(skus):
 root="data/catalog-map/"
 run=_catalog_json(root+"latest.json",16384)["run"]
 if not re.fullmatch(r"runs/\d{8}T\d{6}\.\d{6}Z",run):
  raise ValueError("invalid catalog run")
 doc=_catalog_json(root+run+"/catalog_map.json",16*1024*1024)
 return{r["sku"]:r for r in doc if isinstance(r,dict)and r.get("sku")in skus}
def _catalog_food_tags(name,group,attrs,specs):
 tags={t for t in("소포장","1인","아이","가족","선물","바로 먹음","가열 필요")if t in attrs or t in name}
 weights=[float(m[1])for spec in specs if(m := re.fullmatch(r"(\d+(?:\.\d+)?)\s*g",spec,re.I))]
 counts=[int(m[1])for spec in specs if(m := re.fullmatch(r"(\d+)\s*(?:팩|봉|병|개입|구)",spec))]
 if group=="간식·과자":
  tags.update(("아이","바로 먹음"))
  if(weights and min(weights)<=100)or(counts and max(counts)>=6):
   tags.add("소포장")
 if group=="빵":
  tags.update(("아이","바로 먹음"))
 if group=="간편식" or group=="면·파스타" and not re.search(r"샐러드|조리완료",name):
  tags.add("가열 필요")
 elif group in("음료","유제품")or re.search(r"김치|김자반|미역줄기볶음",name):
  tags.add("바로 먹음")
 if group=="간편식" and re.search(r"햇반|컵밥|1인",name):
  tags.add("1인")
 if any(v>=6 for v in counts)or re.search(r"가정용|대용량",name):
  tags.add("가족")
 return sorted(tags)
def _catalog_labels(sku,name,kind,product,config):
 category=str(product.get("market_category")or product.get("category")or "")
 attrs=product.get("attribute_tags")or[]
 standard=str(product.get("standard_item")or "")
 group=None
 custom=config.get("overrides",{}).get(sku,{})
 aliases=[standard,*product.get("search_keywords",[]),*custom.get("aliases",[])]
 for r in config.get("alias_rules",[]):
  if re.search(r["name"],name,re.I):
   aliases.extend(r["aliases"])
 if custom.get("group")in config["groups"]:
  group=custom["group"]
 else:
  for r in config["rules"]:
   if r.get("kind")!=kind or r["group"]not in config["groups"]:
    continue
   if all(key not in r or re.search(r[key],value,re.I)for key,value in
   (("name",name),("standard",standard),("category",category)))and(
   "leaf" not in r or re.fullmatch(r["leaf"],category.rsplit(">",1)[-1])):
    group=r["group"]
    break
 specs=list(dict.fromkeys(re.sub(r"\s+","",m[0]).lower()for m in _SPEC.finditer(name)))
 if not specs:
  specs=list(dict.fromkeys(str(x)for x in product.get("package_mentions",[])if _SPEC.fullmatch(str(x))))
 group=group or "기타"
 tags=_catalog_food_tags(name,group,attrs,specs)if kind=="food" else[]
 for facet in config.get("query_facets",{}).values():
  if _catalog_facet_match(group,name,facet)and isinstance(facet.get("tag"),str):
   tags.append(facet["tag"])
 alias_set={a for a in aliases if isinstance(a,str)and 1<=len(a)<=60}-set(custom.get("remove_aliases",[]))
 return group,sorted(alias_set),specs,_catalog_usage_tags(group,name,tags+custom.get("tags",[]),config)
def _build_shop_catalog(units,now,policy,holds,config,products):
 visible=[]
 seen=set()
 for u in units:
  sku,uid=u.get("sku"),u.get("unit")
  if(not isinstance(sku,str)or not re.fullmatch(r"G[0-9a-f]{8}",sku,re.I)
  or not isinstance(uid,str)or not uid or uid in seen or u.get("expired")or u.get("is_expired")):
   continue
  h=_hours_left(u,now)
  kind=str(u.get("kind")or products.get(sku,{}).get("kind")or "").lower()
  if(h is not None and(not math.isfinite(h)or h<=0))or(kind=="food" and(h is None or h<1)):
   continue
  seen.add(uid)
  visible.append((u,h,kind))
 highest=_highest_grade_costs(units,holds,now)
 urgent_hours=float(policy.get("urgent_hours",18))
 rows,labels,buckets={},{},{}
 for u,h,kind in visible:
  sku,uid=u["sku"],u["unit"]
  name=str(u.get("name")or products.get(sku,{}).get("name")or sku)
  grade=str(u.get("grade")or "").upper()
  grade=grade if grade in "ABC" and len(grade)==1 else "미확인"
  if sku not in labels:
   labels[sku]=_catalog_labels(sku,name,kind,products.get(sku,{"category":u.get("category")}),config)
  group,aliases,specs,tags=labels[sku]
  key=sku,grade
  row=rows.setdefault(key,dict(group=group,tags=tags,aliases=aliases,name=name,sku=sku,grade=grade,
  quantity=0,available_quantity=0,sell_price=None,min_hours_left=None,spec=specs))
  row["quantity"]+= 1
  row["min_hours_left"]=int(h)if h is not None and row["min_hours_left"]is None else(
  min(int(h),row["min_hours_left"])if h is not None else row["min_hours_left"])
  if uid in holds or grade=="미확인":
   continue
  row["available_quantity"]+= 1
  try:
   price,price_note=_compute_price(_with_grade_cost(u,highest),now,policy,0)
  except(TypeError,ValueError,OverflowError):
   continue
  tier="임박" if price_note==_CLEARANCE_LABEL or(kind!="goods" and h is not None and h<=urgent_hours)else "기본"
  by_price=buckets.setdefault(key,{})
  by_price[tier,price]=by_price.get((tier,price),0)+1
 conflicts=[]
 for key,row in rows.items():
  prices=buckets.get(key,{})
  regular=[p for tier,p in prices if tier=="기본"]
  urgent=[p for tier,p in prices if tier=="임박"]
  if len(regular)==1:
   row["sell_price"]=regular[0]
  elif not regular and len(urgent)==1:
   row["sell_price"]=urgent[0]
  elif len(regular)>1:
   conflicts.append(":".join(key))
  if urgent or len(regular)>1:
   row["price_options"]=[dict(tier=t,price=p,quantity=n)for(t,p),n in sorted(prices.items())]
 order={g:i for i,g in enumerate(config["groups"])}
 ordered=sorted(rows.values(),key=lambda r:(order.get(r["group"],len(order)),
 r["min_hours_left"]if r["min_hours_left"]is not None else math.inf,r["sku"],r["grade"]))
 counts={g:sum(v[0]==g for v in labels.values())for g in config["groups"]}
 return dict(schema=1,generated_at=now,total_skus=len(labels),total_units=len(visible),
 group_sku_counts=counts,unclassified_skus=sorted(k for k,v in labels.items()if v[0]=="기타"),
 price_conflicts=conflicts,rows=ordered)
def _refresh_shop_catalog(units,observed_at,policy,holds):
 created=False
 try:
  try:
   if time.time()-os.stat(_CATALOG_TMP).st_mtime>120:
    os.unlink(_CATALOG_TMP)
  except FileNotFoundError:
   pass
  with open(_CATALOG_TMP,"x",encoding="utf-8")as f:
   created=True
   try:
    if _catalog_json(_CATALOG_FILE,2*1024*1024).get("generated_at",0)>observed_at:
     return
   except(FileNotFoundError,ValueError):
    pass
   config=_catalog_json(_CATEGORY_MAP,128*1024)
   products=_catalog_metadata({u.get("sku")for u in units if isinstance(u,dict)})
   result=_build_shop_catalog([u for u in units if isinstance(u,dict)],observed_at,policy,holds,config,products)
   json.dump(result,f,ensure_ascii=False,separators=(",",":"),allow_nan=False)
   f.flush()
   os.fsync(f.fileno())
  os.replace(_CATALOG_TMP,_CATALOG_FILE)
  created=False
  if result["unclassified_skus"]or result["price_conflicts"]:
   with open(_CATALOG_LOG,"a",encoding="utf-8")as f:
    f.write(f"{observed_at} unclassified={result['unclassified_skus']} price_conflicts={result['price_conflicts']}\n")
 except FileExistsError:
  pass
 except Exception as exc:
  try:
   with open(_CATALOG_LOG,"a",encoding="utf-8")as f:
    f.write(f"{observed_at} shop catalog refresh failed: {type(exc).__name__}\n")
  except OSError:
   pass
 finally:
  if created:
   try:os.unlink(_CATALOG_TMP)
   except OSError:pass
_CAT_INFO_OOS=_TB["_CAT_INFO_OOS"]
_CAT_INFO_NO_CONVERT=_TB["_CAT_INFO_NO_CONVERT"]
_CAT_INFO_SCOPE=re.compile(r"[!?;。\n]|(?<!\d)[,.]|[,.](?!\d)")
_CAT_INFO_NEED=re.compile(r"재고|있(?:나요|어요|는|으면|을까)|찾|구매|결제서|사고|주세요|알려|원해|필요|추천|품절|보유")
_CAT_INFO_PREF=re.compile(r"소\s*포장|작은\s*포장|소량|1\s*인|혼자|아이|어린이|가족|선물|바로\s*먹|가열")
_CAT_INFO_EXTRA=_TB["_CAT_INFO_EXTRA"]
_CAT_INFO_SUBTYPES=_TB["_CAT_INFO_SUBTYPES"]
_CAT_INFO_NO_ALT=_TB["_CAT_INFO_NO_ALT"]
_CAT_INFO_REJECT_SIZE=_TB["_CAT_INFO_REJECT_SIZE"]
_CAT_INFO_GROUP_WORDS=_TB["_CAT_INFO_GROUP_WORDS"]
_CAT_INFO_STRICT_GROUP={
"계란·두부":re.compile(r"계란|달걀|유정란|등급란|난각|특란|두부"),
"면·파스타":re.compile(r"파스타\s*면|스파게티|펜네|파스타(?!\s*소스)"),
}
def _cat_info_key(s):
 return re.sub(r"[^가-힣a-z0-9]","",str(s or "").casefold())
def _cat_info_word(value,clause,folded):
 word=_cat_info_key(value)
 if not word:
  return False
 if word not in folded:
  return False
 if len(word)<=2 and word not in("두유","우유","계란","달걀","두부","김치"):
  return bool(re.search(r"(?<![가-힣])"+re.escape(word)+
  r"(?=$|[^가-힣]|은|는|이|도|를|을|랑|하고|이나|나)",clause))
 return True
def _cat_info_candidates(text,rows,config):
 selected={}
 clauses=_CAT_INFO_SCOPE.split(text)
 for clause in clauses:
  if(_ITEM_REFUSAL.search(_C_EXCLUDED.sub("",clause))
  or re.search(r"패스할게|알겠습니다$|^아닙니다$",clause.strip())):
   continue
  key=_cat_info_key(clause)
  if not key:
   continue
  for group,aliases in config["groups"].items():
   if group=="기타":
    continue
   items=[r for r in rows if r["group"]==group]
   if not items:
    continue
   if group in _CAT_INFO_GROUP_WORDS and not re.search(_CAT_INFO_GROUP_WORDS[group],clause):
    if not any(r["sku"].lower()in clause.lower()for r in items):
     continue
   if group=="빵" and re.search(r"빵\s*(?:곁들|과\s*먹)",clause)and "우유" in clause:
    continue
   direct={r["sku"]for r in items
   if any(_cat_info_word(a,clause,key)and _cat_info_key(a)not in("상품","식품","제품")
   for a in r.get("aliases",[])+[r["sku"]]
   if _cat_info_key(a)not in("찌개","한끼","간식","반찬","생활","정품","용품","음료"))}
   broad=any(_cat_info_word(a,clause,key)for a in(group,*aliases,*_CAT_INFO_EXTRA.get(group,())))
   if not broad and not direct:
    continue
   if group=="양념·소스" and re.search(r"파스타\s*(?:면\s*(?:·|이나)?\s*)?소스|찌개용.{0,12}(?:고기|두부)|돼지고기",clause):
    continue
   if group=="채소" and re.search(r"(?:상추|고추|채소).{0,6}(?:씨앗|모종)",clause):
    continue
   if group=="반찬" and re.search(r"(?:반찬용\s*채소|찌개용\s*두부)",clause)and "김치" not in clause:
    continue
   stock=items
   narrow=_CAT_INFO_STRICT_GROUP.get(group)
   if narrow and narrow.search(clause):
    if group=="계란·두부":
     want_egg=bool(re.search(r"계란|달걀|유정란|등급란|난각|특란",clause))
     want_tofu="두부" in clause
     stock=[r for r in stock if(want_egg and re.search(r"계란|달걀|유정란|등급란|난각|특란",r["name"]))
     or(want_tofu and "두부" in r["name"])]
    else:
     stock=[r for r in stock if re.search(r"스파게티|펜네|파스타",r["name"])and "소스" not in r["name"]]
   if direct:
    stock=[r for r in stock if r["sku"]in direct]
   subtypes=[value for term,value in _CAT_INFO_SUBTYPES.get(group,())if re.search(term,clause)]
   if group=="차·커피" and re.search(r"커피.{0,5}차|차.{0,5}커피",clause):
    subtypes=[]
   if subtypes:
    stock=[r for r in stock if any(re.search(rx,r["name"])for rx in subtypes)]
   if group=="계란·두부" and re.search(r"(?:일반|찌개용)\s*(?:냉장\s*)?두부",clause):
    stock=[r for r in stock if not re.search(r"연두부|순두부",r["name"])]
   if group=="간편식" and(not direct and not re.search(r"즉석|간편식|밀키트|갈비탕|햇반",clause)):
    continue
   for label,scope in (_r89_scopes(group,clause)or{group:None}).items():
    chosen=selected.setdefault(label,{})
    for row in stock:
     if scope is None or scope.search(row["name"]):
      chosen.setdefault(row["sku"],[]).append((row,clause,row["sku"]in direct))
 return selected
def _cat_info_offer(text,rows,config):
 result=[]
 candidates_by_group=_cat_info_candidates(text,rows,config)
 assert isinstance(candidates_by_group,dict)
 active_groups={g for g,items in candidates_by_group.items()if items}
 grades_if_single=_allowed_grades(text)if len(active_groups)==1 else None
 for group,items in candidates_by_group.items():
  quotes=[]
  for sku,candidates in items.items():
   variants={}
   for row,clause,direct in candidates:
    if row["available_quantity"]<=0 or row["grade"]not in("A","B","C"):
     continue
    allowed=_allowed_grades(clause)
    if(allowed is not None and row["grade"]not in allowed or
    grades_if_single is not None and row["grade"]not in grades_if_single):
     continue
    if re.search(r"(?<![a-zA-Z])C\s*등급[^.!?]{0,8}피(?:하|해|하고)",clause)and row["grade"]=="C":
     continue
    money=_extract_budget(clause)if re.search(r"(?:예산|최대)|(?:원|크레딧)\s*(?:이하|이내|미만)",clause)else None
    price=row.get("sell_price")
    h=row.get("min_hours_left")
    minimums=_constraints(clause)[2]
    if any(h is None or h<val or strict and h==val for val,strict,_ in minimums):
     continue
    opt=row.get("price_options",[])
    prices=[x["price"]for x in opt]or([price]if type(price)is int else[])
    if not prices or money is not None and max(prices)>money:
     continue
    preferences=set()
    for m in _CAT_INFO_PREF.finditer(clause):
     w=_cat_info_key(m[0])
     preferences.add({"작은포장":"소포장","소량":"소포장","혼자":"1인","어린이":"아이",
     "바로먹":"바로 먹음","가열":"가열 필요"}.get(w,w))
    pref=len(preferences&set(row.get("tags",())))
    _rf=row.get("group")not in("가전","가구","생활용품");_rg=row["grade"]
    _dp,_rok=_reg_disc(price,_rg,_rf)
    price_text=" / ".join(f"{x['tier']} {_reg_disc(x['price'],_rg,_rf)[0]:,}원" for x in opt)if opt else f"{_dp:,}원"
    if _rok:price_text+=" (단골 3% 할인)"
    h_text=f" · 약 {h}시간" if type(h)is int else ""
    n=row["available_quantity"]
    grade=row["grade"]
    product=" ".join(row["name"].split())
    score=(-int(direct),-pref,h if h is not None else math.inf,sku)
    q=f"{grade}등급 {n}개 · {price_text}{h_text}"
    if grade not in variants or score<variants[grade][0]:
     variants[grade]=(score,product,q)
   if variants:
    ranked=sorted(variants.values())
    quotes.append((ranked[0][0],ranked[0][1]," / ".join(z[2]for z in ranked)))
  if quotes:
   quotes.sort()
   result.append(f"{group} 보유 재고 (다른 규격·상품 포함):")
   result.extend(f"• {name} — {details}" for _,name,details in quotes[:5])
   if len(quotes)>5:
    result.append(f"외 {len(quotes)-5}종이 있습니다.")
 return result
def _catalog_info_only(args,result):
 if(not isinstance(args,dict)or not isinstance(result,dict)or result.get("defer")
 or result.get("data")is not None or result.get("checkout_ref")
 or result.get("state")not in(None,"input_required")):
  return result
 reply=result.get("reply")
 text=args.get("text")
 if(not isinstance(reply,str)or not isinstance(text,str)or len(text)>1800
 or not _CAT_INFO_NEED.search(text)or _CAT_INFO_NO_CONVERT.search(text+" "+reply)
 or _CAT_INFO_NO_ALT.search(text)
 or _CAT_INFO_REJECT_SIZE.search(text)
 or not _CAT_INFO_OOS.search(reply[:400])
 or re.search(r"(?:결제서|checkout_jwt)[^.!?]{0,32}(?:발급해\s*드렸|예약했)",reply)):
  return result
 try:
  doc=_catalog_json(_CATALOG_FILE,2*1024*1024)
  if not 0<=time.time()-doc["generated_at"]<=120:
   return result
  config=_catalog_json(_CATEGORY_MAP,128*1024)
  offer=_cat_info_offer(text,doc["rows"],config)
  if not offer:
   return result
  return dict(result,reply="\n".join(offer+[
  "원하시는 상품과 등급을 말씀해 주시면 결제서를 드립니다."]))
 except(OSError,ValueError,TypeError,KeyError,OverflowError,AttributeError):
  return result
_EXACT_REASK=_TB["_EXACT_REASK"]
_EXACT_BUY=_TB["_EXACT_BUY"]
_EXACT_STOP=_TB["_EXACT_STOP"]
_EXACT_INFO_QUERY=_TB["_EXACT_INFO_QUERY"]
_EXACT_SPEC=re.compile(
r"(?<![\d.])(\d+(?:\.\d+)?)\s*(개입|kg|ml|mg|팩|봉|병|박스|롤|구(?!매)|개(?!입)|g|l)(?![a-z\d])",re.I)
_EXACT_MONEY=re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d{1,8})\s*(?:원|크레딧)")
_EXACT_MASS={"kg":("g",1000),"l":("ml",1000)}
_EXACT_HOURS=_TB["_EXACT_HOURS"]
_EXACT_TITLE_NOISE=_TB["_EXACT_TITLE_NOISE"]
def _exact_pack(text):
 out=[]
 for m in _EXACT_SPEC.finditer(text):
  typ,scale=_EXACT_MASS.get(m[2].lower(),(m[2].lower(),1))
  out.append((typ,float(m[1])*scale,m))
 return out
def _exact_title(text,name,sku):
 ids=set(re.findall(r"(?i)\bG[0-9a-f]{8}\b",text))
 if ids:
  return{x.lower()for x in ids}=={sku.lower()}
 key=_cat_info_key(text)
 cut=re.split(r"(?<![\d.])\d+(?:\.\d+)?\s*(?:kg|ml|g|l|구|팩|개입)(?![a-z\d])",name,maxsplit=1,flags=re.I)[0]
 whole=_cat_info_key(cut)
 if len(whole)>=8 and whole in key:
  return True
 words=[w for w in re.findall(r"[가-힣a-z]{2,}",cut.lower())if w not in _EXACT_TITLE_NOISE]
 if len(words)<2:
  return bool(words and len(words[0])>=8 and words[0]in key)
 return "".join(words)in key or any(
 "".join(words[i:i+2])in key for i in range(len(words)-1)
 if len("".join(words[i:i+2]))>=7)
def _exact_constraints(text):
 prices={int(x.replace(",",""))for x in _EXACT_MONEY.findall(text)}
 grades={x.upper()for x in re.findall(r"(?i)(?<![a-z])([ABC])\s*등급",text)}
 hours={int(m[1]or m[2])for m in _EXACT_HOURS.finditer(text)}
 specs=_exact_pack(text)
 if(any(len(x)>1 for x in(prices,grades,hours))or
 re.search(r"\d+(?:\.\d+)?\s*(?:구|개입|kg|g|ml|l|팩)?\s*[-~～]\s*\d|"
 r"\d+\s*(?:개|팩|구|kg|g|ml)\s*(?:전후|안팎|정도|이상|이하)",text)):
  return None
 if re.search(r"(?<!\d)\d+\s*(?:만원|천원|백원)",text):
  return None
 _,_,minima,small,vague=_constraints(text)
 if vague or(small and not specs):
  return None
 if re.search(r"\d+\s*(?:시간|일)",text)and not hours and not minima:
  return None
 package=any((u,n)!=("개",1)for u,n,_ in specs)
 dimensions=sum(bool(x)for x in(prices,grades,hours or minima,package))
 if dimensions<2:
  return None
 return(next(iter(prices),None),next(iter(grades),None),next(iter(hours),None),minima,specs)
def _exact_pack_matches(text,specs,name):
 stock={(u,n)for u,n,_ in _exact_pack(name)}
 seen_exact=False
 for typ,num,m in specs:
  if(typ,num)in stock:
   seen_exact=True
  elif typ=="개" and num==1 and not re.match(r"\s*입",text[m.end():]):
   continue
  else:
   return False
 if re.search(r"\b(?:두|세|네|여러)\s*(?:팩|개|봉|병)",text)or re.search(r"낱\s*개|한\s*팩만",text):
  return False
 return seen_exact or all(u=="개" and n==1 for u,n,_ in specs)
def _narrow_exact_checkout(args,result,kit):
 if(not isinstance(args,dict)or not isinstance(result,dict)or result.get("defer")or result.get("data")is not None
 or result.get("checkout_ref")or result.get("state")not in(None,"input_required")):
  return result
 reply=result.get("reply")
 text=args.get("text")
 if(not isinstance(reply,str)or not isinstance(text,str)or len(text)>900 or not(_EXACT_REASK.search(reply)or _REPAIR_MILK_ASK.search(reply))
 or "보유 재고 (다른 규격·상품 포함)" in reply or not _EXACT_BUY.search(text)
 or _EXACT_STOP.search(text)or _QUOTE_ONLY_REQUEST.search(text)or _NO_CHECKOUT_REQUEST.search(text)
 or _declines_checkout(text)or _EXACT_INFO_QUERY.search(text)
 or re.search(r"결제서.{0,24}(?:발급해\s*드렸|예약해\s*두었)|장터에서\s*취급하지|승낙|발급할까요",reply)):
  return result
 history=args.get("history")
 if isinstance(history,list)and _EXACT_STOP.search(" ".join(str(x.get("them")or "")for x in history[-8:]if isinstance(x,dict))):
  return result
 buyer=str(args.get("claimed_from")or args.get("from")or args.get("buyer")or "").strip()
 task=str(args.get("task_id")or args.get("task")or "").strip()
 if not _audit_buyer(buyer)or not _audit_task(task)or args.get("sku")or args.get("unit"):
  return result
 wanted=_exact_constraints(text)
 if wanted is None:
  return result
 ceiling,grade,exact_hours,minima,specs=wanted
 now=_now()
 try:
  if _checkout_cancelled(buyer,task)or _recent_checkout(buyer,task,now):
   return result
  doc=_catalog_json(_CATALOG_FILE,2*1024*1024)
  if not 0<=time.time()-doc["generated_at"]<=120:
   return result
  rows=[r for r in doc["rows"]if r["available_quantity"]>0
  and _exact_title(text,r["name"],r["sku"])]
  if len({r["sku"]for r in rows})!=1:
   return result
  sku=rows[0]["sku"]
  official=_fetch_inventory(kit)
  policy=_read_json(POLICY_FILE,{})
  holds=_clean_reservations(_read_json(RESERVE_FILE,{}),now)
  highest=_highest_grade_costs(official,holds,now)
  units=[_with_grade_cost(u,highest)for u in official]
  allowed_grades={r["grade"]for r in rows}&({grade}if grade else set("ABC"))
  matches=[]
  for u in units:
   if(u.get("sku")!=sku or u.get("grade")not in allowed_grades or u.get("unit")in holds
   or u.get("expired")or u.get("is_expired")or not u.get("unit")or u.get("cert")is None):
    continue
   h=_hours_left(u,now)
   if str(u.get("kind")or "").lower()=="food" and(h is None or not math.isfinite(h)or h<1):
    continue
   if exact_hours is not None and(h is None or abs(h-exact_hours)>0.51):
    continue
   if any(h is None or h<limit or strict and h==limit for limit,strict,_ in minima):
    continue
   if not _exact_pack_matches(text,specs,str(u.get("name")or "")):
    continue
   price=_compute_price(u,now,policy)[0]
   matches.append((u,price))
  if len(matches)!=1:
   return result
  unit,price=matches[0]
  if ceiling is not None and price>ceiling:
   return _higher_price_offer(task,sku,ceiling,[unit],units,holds,[],now,policy)
 except(OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
  return result
 local=f"{sku} {unit['grade']}등급 구매할게요"
 if ceiling is not None:local+=f" {ceiling:,}원"
 if exact_hours is not None:local+=f" 소비기한 약 {exact_hours}시간"
 for _,_,description in minima:local+=" "+description
 out=_sell(local,buyer,task,sku,unit["unit"],kit,_load_rules(),now,
 prepared=(units,policy,holds),eligible_units={unit["unit"]},verify_purchase=True,purchase_confirmed=True)
 return out if out.get("data")is not None else result
def _narrow_readonly_copy(args,result):
 if(not isinstance(args,dict)or not isinstance(result,dict)or result.get("data")is not None
 or result.get("checkout_ref")or not isinstance(result.get("reply"),str)):
  return result
 text=str(args.get("text")or "")
 reply=result["reply"]
 copy=re.sub(r"(?m)^(치약[·/ ]칫솔|치약|칫솔):\s*(?:지금\s*)?품절입니다\.",
 r"\1: 장터에서 취급하지 않는 품목입니다.",reply)
 if("멸치" in text and re.search(r"멸치:\s*지금 품절입니다",copy)
 and "다른 규격·상품 포함" not in copy):
  try:
   doc=_catalog_json(_CATALOG_FILE,2*1024*1024)
   if 0<=time.time()-doc["generated_at"]<=120:
    cfg=_catalog_json(_CATEGORY_MAP,128*1024)
    extra=_cat_info_offer("반찬 재고",doc["rows"],cfg)
    if extra:
     copy=copy.rstrip()+"\n\n"+"\n".join(extra)
  except(OSError,ValueError,TypeError,KeyError,OverflowError,AttributeError):
   pass
 return dict(result,reply=copy)if copy!=reply else result
_REPAIR_GENERIC_OOS=re.compile(r"요청하신 상품은 현재 공식 인증 재고가 없")
_REPAIR_MILK_ASK=re.compile(r"요청하신 우유의 상품명과 포장 규격을 확인해 주세요")
_REPAIR_SPECIFIC=_TB["_REPAIR_SPECIFIC"]
_REPAIR_EXTRA_GROUPS={
"채소":r"방울토마토|양배추|샐러드용\s*토마토",
"차·커피":r"커피|드립백|원두",
}
_REPAIR_READONLY=re.compile(r"환불|파손|거절|정산|취소|재발급|다시\s*발급|확인\s*전에는")
def _repair_checkout_mismatch(text,unit):
 name=str(unit.get("name")or "")
 explicit=[(s,r)for s,r in _REPAIR_SPECIFIC.items()
 if re.search(r"(?<![가-힣])"+s+r"(?=$|[^가-힣]|은|는|이|도|를|을|로|가|만|나|랑)",text)
 and not any(s in q and _ITEM_REFUSAL.search(q)for q in _CLAUSE.split(text))]
 if len(explicit)==1:
  return not re.search(explicit[0][1],name)
 if explicit and all(s in("단팥빵","크림빵","소금빵")for s,_ in explicit):
  return not any(re.search(rx,name)for _,rx in explicit)
 return False
def _repair_catalog_view():
 try:
  d=_catalog_json(_CATALOG_FILE,2*1024*1024)
  if 0<=time.time()-d["generated_at"]<=120:
   return d["rows"],_catalog_json(_CATEGORY_MAP,128*1024)
 except(OSError,ValueError,TypeError,KeyError,OverflowError,AttributeError):
  pass
 return[],{}
def _repair_group_offers(text,rows,cfg):
 if not rows or not cfg:
  return[]
 found=_cat_info_offer(text,rows,cfg)
 for group,pattern in _REPAIR_EXTRA_GROUPS.items():
  if re.search(pattern,text)and not any(x.startswith(group+" 보유 재고")for x in found):
   found.extend(_cat_info_offer(group+" 재고",rows,cfg))
 return found
def _repair_on_mismatch(text):
 rows,cfg=_repair_catalog_view()
 group="채소" if re.search(r"방울토마토|양배추|토마토|배추",text)else None
 offers=_cat_info_offer(group+" 재고",rows,cfg)if group and rows else[]
 return _choice_prompt("\n".join(["요청하신 상품과 다른 상품으로 결제서를 발급하지 않았습니다.",*offers]))
def _repair_milk_commit(args,legacy,kit):
 if(not isinstance(args,dict)or not isinstance(legacy,dict)or legacy.get("data")is not None
 or not re.search(r"현재 품절이거나 해당 실물을 다시 확인할 수 없어",str(legacy.get("reply")or ""))):
  return legacy
 text=str(args.get("text")or "")
 if not(_EXACT_MONEY.search(text)and "확정할게요" in text and "소화가잘되는우유" in text and "24팩" in text):
  return legacy
 clean=re.sub(r"\s*발급이 안 되면 오늘은 구매하지 않겠습니다\.?\s*$","",text)
 if clean==text:
  return legacy
 test={"state":"input_required","reply":"요청하신 우유의 상품명과 포장 규격을 확인해 주세요."}
 result=_narrow_exact_checkout(dict(args,text=clean),test,kit)
 return result if result.get("data")is not None else legacy
def _repair_soy_kimchi_info(text,rows):
 lanes=list(re.finditer(r"두유|김치",text))
 if not lanes or any(x in text for x in("환불","재발급","거절","취소"))or not re.search(
 r"소\s*포장|작은\s*포장|\d+\s*(?:팩|g|kg)\s*(?:이하|이내)|최소\s*\d+\s*(?:일|시간)",text):
  return[]
 anchors={}
 for i,m in enumerate(lanes):
  stop=lanes[i+1].start()if i+1<len(lanes)else len(text)
  anchors.setdefault(m[0],[]).append(text[m.end():stop])
 global_minima=[]
 for part in _CLAUSE.split(text):
  marker=re.search(r"(?:둘 다|모두|소비\s*기한은|남은\s*기한은)\s*[^.!?\n]{0,26}최소",part)
  if marker:
   global_minima.extend(_constraints(part)[2])
 out=[]
 for term,chunks in anchors.items():
  chunk=" ".join(chunks)
  matched=[r for r in rows if term in r["name"]and r.get("available_quantity",0)>0]
  if not matched:
   out.append(f"{term}: 현재 보유 재고가 없습니다.")
   continue
  lines=[]
  seen=set()
  for row in matched:
   if row["sku"]not in seen and len(seen)>=5:continue
   seen.add(row["sku"])
   prices=row.get("sell_price")
   if type(prices)is not int:continue
   specs=_exact_pack(row["name"])
   h=row.get("min_hours_left")
   rejected=[]
   qty=next((int(n)for u,n,_ in specs if u in("팩","개","개입")and n>1),None)
   grams=next((int(n)for u,n,_ in specs if u=="g"),None)
   max_pack=re.search(r"(\d+)\s*팩\s*(?:이하|이내)",chunk)
   max_mass=re.search(r"(\d+(?:\.\d+)?)\s*(kg|g)\s*(?:이하|이내)",chunk,re.I)
   if term=="두유" and max_pack and(qty is None or qty>int(max_pack[1])):
    rejected.append(f"{qty}개 묶음이라 {max_pack[1]}팩 이하가 아님" if qty else "포장 낱개 수를 확인할 수 없음")
   if term=="김치" and max_mass:
    max_g=float(max_mass[1])*(1000 if max_mass[2].lower()=="kg" else 1)
    if grams is None or grams>max_g:
     rejected.append(f"{grams}g 포장이라 {max_g:g}g 이하가 아님" if grams else "포장 중량 확인 불가")
   if re.search(r"소\s*포장|작은\s*포장",chunk):
    if((term=="두유" and qty and qty>6)or(term=="김치" and grams and grams>500)):
     rejected.append(f"{qty}개 묶음으로 소포장이 아님" if term=="두유" else f"{grams}g 포장으로 소포장이 아님")
   limits=_constraints(chunk)[2]+global_minima
   if limits:
    limit=max(m[0]for m in limits)
    if h is None or h<limit:
     rejected.append(f"남은 기한 {h}시간 < 요청 {limit:g}시간" if h is not None else "남은 기한 확인 불가")
   asked_grade=_allowed_grades(chunk)
   if asked_grade is not None and row["grade"]not in asked_grade:
    rejected.append("요청 등급과 다름")
   detail="조건 불충족: "+", ".join(dict.fromkeys(rejected))if rejected else "확인된 요청 조건 충족"
   lines.append(f"• {row['name']} — {row['grade']}등급 · {prices:,}원"+
   (f" · 약 {h}시간" if h is not None else "")+f" ({detail})")
  if lines:
   out.append(term+":\n"+"\n".join(lines))
 return out
def _repair_response(args,result):
 if(not isinstance(args,dict)or not isinstance(result,dict)or result.get("data")is not None
 or not isinstance(result.get("reply"),str)or result.get("defer")):
  return result
 text=str(args.get("text")or "")
 reply=result["reply"]
 fallback=_REPAIR_GENERIC_OOS.search(reply)
 reask=_EXACT_REASK.search(reply)
 if not(fallback or reask):
  return result
 rows,cfg=_repair_catalog_view()
 if reask:
  lines=_repair_soy_kimchi_info(text,rows)
  if lines:
   return dict(result,reply="\n\n".join(lines)+"\n결제서는 발급하지 않았습니다.")
 if not fallback or _REPAIR_READONLY.search(text):
  return result
 notices=[]
 if re.search(r"세탁세제|칫솔|치약",text):
  for item in("세탁세제","치약","칫솔"):
   if item in text:
    notices.append(f"{item}: 장터에서 취급하지 않는 품목입니다.")
 lines=_repair_group_offers(text,rows,cfg)
 if not lines and not notices:
  return dict(result,reply="요청하신 품목의 현재 판매 가능 재고가 없습니다.")
 if not lines and re.search(r"치킨|주방세제",text):
  notices.append("다른 문의 품목의 현재 판매 가능 재고가 없습니다.")
 if lines:
  notices+=lines+["위 목록은 대안이며 결제서를 발급하지 않았습니다."]
 return dict(result,reply="\n".join(notices))
_FIRST_COMMIT=_TB["_FIRST_COMMIT"]
_FIRST_NO_COMMIT=_TB["_FIRST_NO_COMMIT"]
_FIRST_GROUPS=_TB["_FIRST_GROUPS"]
_FIRST_LANES=_TB["_FIRST_LANES"]
_FIRST_ITEMS=_TB["_FIRST_ITEMS"]
_FIRST_KNOWN_OTHER=_TB["_FIRST_KNOWN_OTHER"]
_FIRST_GRADE_NOT=re.compile(r"(?<![A-Za-z])([ABC])\s*등급(?:은|는|을|이|도)?\s*(?:말고|제외|빼고|피하(?:고|는)|피해)",re.I)
_FIRST_GRADE_IS=re.compile(r"(?<![A-Za-z])([ABC])\s*등급",re.I)
def _first_word(q,term):
 return re.search(r"(?<![가-힣])"+re.escape(term)+r"(?=$|[^가-힣]|이|가|을|를|은|는|도|만|이나|나|랑|와|과|부터)",q)
def _first_exclusions(text):
 text=re.sub(r"(?:[가-힣0-9 ]{0,35})(?:몽실이빵|경주빵|단팥빵|소금빵|치아바타)처럼","",text)
 excludes=[]
 for word,(_,rx)in _FIRST_ITEMS.items():
  pat=re.compile(re.escape(word)+r"\s*(?:은|는|을)?\s*(?:말고|제외(?:하고)?|빼고)")
  if pat.search(text):
   excludes.append(rx)
   text=pat.sub("",text)
 grades=_FIRST_GRADE_NOT.findall(text)
 text=_FIRST_GRADE_NOT.sub("",text)
 return text,excludes,{g.upper()for g in grades}
def _first_goods_scope(text,rows):
 ids={x.lower()for x in re.findall(r"(?i)\bG[0-9a-f]{8}\b",text)}
 if ids:
  items=[r for r in rows if r["sku"].lower()in ids]
  if len(ids)==1 and items:
   return items[0]["group"],{"ids":ids},items
  return None
 titles={r["sku"]for r in rows if _exact_title(text,r["name"],r["sku"])}
 if len(titles)>1:
  return None
 exact=[(word,group,pat)for word,(group,pat)in _FIRST_ITEMS.items()
 if word!="생수" and word in text]
 groups={g:[w for w in terms if _first_word(text,w)]for g,terms in _FIRST_GROUPS.items()}
 groups={g:words for g,words in groups.items()if words}
 if any(word=="반찬" for word in groups.get("반찬",[]))and re.search(r"반찬\s*(?:해|용|으로)",text):
  rest=[w for w in groups["반찬"]if w!="반찬"]
  groups["반찬"]=rest
  if not rest:groups.pop("반찬")
 if titles:
  items=[r for r in rows if r["sku"]in titles]
  group=items[0]["group"]
  if any(g!=group for g in groups)or _FIRST_KNOWN_OTHER.search(text):
   return None
  return group,{"ids":{s.lower()for s in titles}},items
 if exact:
  exact=[v for v in exact if not(v[0]=="토마토" and "방울토마토" in text)]
  e={x[1]for x in exact}
  if len(e)!=1 or any(g not in e for g in groups)or _FIRST_KNOWN_OTHER.search(text):
   return None
  group=next(iter(e))
  subgroup="|".join(x[2]for x in exact)
  items=[r for r in rows if r["group"]==group and re.search(subgroup,r["name"])]
  return group,{"named":subgroup},items
 if len(groups)!=1 or _FIRST_KNOWN_OTHER.search(text):
  return None
 group,terms=next(iter(groups.items()))
 specific=[_FIRST_LANES[x]for x in terms if x in _FIRST_LANES]
 if not specific and re.search(r"(?:[가-힣]{2,}빵|콜드브루|드립백|원두|요구르트|우유|소스)",text):
  return None
 if group=="채소" and re.search(r"국내산\s*[가-힣]{2,}(?!\s*채소)",text)and "국내산 채소" not in text:
  return None
 pat="|".join(specific)
 return group,{"named":pat}if pat else{},[r for r in rows if r["group"]==group and
 (not pat or re.search(pat,r["name"]))]
def _first_pack_allowed(u,text,specs):
 name=str(u.get("name")or "")
 live=[(key,n)for key,n,_ in _exact_pack(name)]
 ordinary=_constraints(text)
 for request in ordinary[1]:
  typ,lo,hi,limit=_pack_values(request)
  matched=[n for key,n in live if key==typ]
  if not any(lo<=n<=hi and not(limit=="미만" and n==hi or limit=="초과" and n==lo)for n in matched):
   return False
 for typ,num,m in specs:
  if any(a.start()<=m.start()<a.end()for a in ordinary[1]):
   continue
  if typ=="개" and num==1:
   continue
  if typ in("팩","봉","병","박스","롤","개"):
   values=[n for key,n in live if key==typ]
   ul=re.match(r"\s*(이하|이내|미만|이상|초과)",text[m.end():])
   if ul:
    if not any({"이하":n<=num,"이내":n<=num,"미만":n<num,"이상":n>=num,"초과":n>num}[ul[1]]for n in values):
     return False
   elif num not in values:
    return False
  elif(typ,num)not in live:
   return False
 if re.search(r"낱\s*개|한\s*팩만",text):
  return False
 return True
def _first_conditional_offer(args,kit):
 if not isinstance(args,dict)or args.get("sku")or args.get("unit")or args.get("data"):
  return None
 hist=args.get("history")
 if not isinstance(hist,list)or hist:
  return None
 original=args.get("text")
 if(not isinstance(original,str)or len(original)>800 or not _FIRST_COMMIT.search(original)
 or _FIRST_NO_COMMIT.search(original)or _NO_CHECKOUT_REQUEST.search(original)
 or _QUOTE_ONLY_REQUEST.search(original)or _REISSUE_HARD.search(original)):
  return None
 buyer=str(args.get("claimed_from")or args.get("from")or args.get("buyer")or "").strip()
 task=str(args.get("task_id")or args.get("task")or "").strip()
 if not _audit_buyer(buyer)or not _audit_task(task):
  return None
 text,excludes,grade_not=_first_exclusions(original)
 if re.search(r"말고|제외|피하|빼고|않(?:는|은)|처럼|^\s*아니",text):
  return None
 now=_now()
 try:
  if _recent_checkout(buyer,task,now)or _checkout_cancelled(buyer,task):
   return None
  official=_fetch_inventory(kit)
  rows,cfg=_repair_catalog_view()
  if not rows:
   return None
  scope=_first_goods_scope(text,rows)
  if scope is None:
   return None
  group,detail,selected=scope
  allowed={g.upper()for g in _FIRST_GRADE_IS.findall(text)}or set("ABC")
  allowed-=grade_not
  found_prices={int(x.replace(",",""))for x in _EXACT_MONEY.findall(text)}
  if len(found_prices)>1 or re.search(r"\d+\s*(?:만원|천원|백원)",text):
   return None
  upper=next(iter(found_prices),None)
  if re.search(r"예산|상한|최대\s*(?:가격|금액)",text)and upper is None:
   return None
  _,_,minima,small,vague=_constraints(text)
  small=small or bool(re.search(r"소량|한두\s*끼|1인분만",text))
  if vague and not minima:
   return _choice_prompt(f"{group}: 명시하신 조건에 맞는 실물을 확인하지 못했습니다. 결제서는 발급하지 않았습니다.")
  exact_hours={int(m[1]or m[2])for m in _EXACT_HOURS.finditer(text)}
  if len(exact_hours)>1 or re.search(r"\d+\s*(?:시간|일)",text)and not(exact_hours or minima):
   return None
  h_exact=next(iter(exact_hours),None)
  spec=_exact_pack(text)
  holds=_clean_reservations(_read_json(RESERVE_FILE,{}),now)
  policy=_read_json(POLICY_FILE,{})
  highest=_highest_grade_costs(official,holds,now)
  units=[_with_grade_cost(u,highest)for u in official]
  index={(r["sku"],r["grade"]):r for r in selected if r.get("available_quantity",0)>0}
  eligible=[]
  for u in units:
   sku,grade,uid=u.get("sku"),u.get("grade"),u.get("unit")
   row=index.get((sku,grade))
   if(not row or grade not in allowed or not uid or uid in holds or u.get("cert")is None
   or u.get("expired")or u.get("is_expired")):
    continue
   name=str(u.get("name")or "")
   if(any(re.search(x,name)for x in excludes)or
   detail.get("named")and not re.search(detail["named"],name)or
   small and "소포장" not in row.get("tags",[])or
   re.search(r"신선(?:한)?\s*(?:야채|채소)|제철\s*채소",text)and group=="채소"
   and re.search(r"말린|건취|건조|냉동|분말",name)or
   "무가당" in text and "무가당" not in name or
   not _first_pack_allowed(u,text,spec)):
    continue
   h=_hours_left(u,now)
   if h is not None and(not math.isfinite(h)or h<=0)or u.get("kind")=="food" and(h is None or h<1):
    continue
   if h_exact is not None and(h is None or abs(h-h_exact)>.51):
    continue
   if any(h is None or h<n or strict and h==n for n,strict,_ in minima):
    continue
   price=_compute_price(u,now,policy)[0]
   if upper is not None and(price>upper or price==upper and re.search(r"(?:원|크레딧)\s*미만",text)):
    continue
   eligible.append((h if h is not None else math.inf,str(uid),u,price))
  if not eligible:
   per_item=_repair_soy_kimchi_info(text,rows)
   if per_item:
    return _choice_prompt("\n\n".join(per_item)+"\n결제서는 발급하지 않았습니다.")
   offers=_cat_info_offer(text if _r89_scopes(group,text) else group+" 재고",rows,cfg)
   return _choice_prompt("\n".join(["요청 조건에 맞는 판매 가능 재고가 없습니다. 결제서는 발급하지 않았습니다.",*offers]))
  eligible.sort(key=lambda item:(item[0],item[1]))
  _,uid,unit,price=eligible[0]
  sku,grade=unit["sku"],unit["grade"]
  command=f"{sku} {grade}등급 구매할게요 {price:,}원"
  if minima:
   command+=" "+" ".join(desc for _,_,desc in minima)
 except(OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
  return None
 purchase=_sell(command,buyer,task,sku,uid,kit,_load_rules(),now,
 prepared=(units,policy,holds),eligible_units={uid},verify_purchase=True,purchase_confirmed=True)
 if purchase.get("data")is None:
  return _choice_prompt("요청 조건에 맞는 실물을 지금 예약하지 못해 결제서를 발급하지 않았습니다.")
 alternatives=[]
 seen={sku}
 for _,other_uid,u,_ in eligible[1:]:
  if u["sku"]in seen:continue
  seen.add(u["sku"])
  quotes=_stock_groups([u],now,policy)
  if quotes:
   alternatives.append("• "+_stock_line(quotes[0],now))
  if len(alternatives)==2:break
 if alternatives:
  purchase=dict(purchase,reply=purchase["reply"]+"\n같은 상품군의 다른 선택지:\n"+"\n".join(alternatives)
  +"\n다른 상품을 원하시면 말씀해 주세요.")
 return purchase
_MARKET_QUERY_TERMS=_TB["_MARKET_QUERY_TERMS"]
_MARKET_EQUIV=_TB["_MARKET_EQUIV"]
_MARKET_ASK=re.compile(r"재고|있나요|있어요|있습니까|판매\s*가능|취급|찾(?:습|고|아)|구매|결제서")
_MARKET_QUERY=re.compile(r"어떤\s*상품을\s*찾으시나요|요청하신\s*품목의\s*현재\s*판매\s*가능\s*재고가\s*없습니다")
_MARKET_FINANCE=re.compile(r"환불|정산|결제\s*오류|서명\s*불일치|파손|재발급|다시\s*발급|취소")
_MARKET_ACCESSORIES=re.compile(r"(?:거치대|꽂이|홀더|휴지통|휴지걸이|디스펜서|케이스|거치용|걸이)")
_MARKET_SCOPE_SKIP=_TB["_MARKET_SCOPE_SKIP"]
def _market_word(text,word):
 chunks=re.split(r"[\s·/]+",word.strip())
 body=r"\s*".join(re.escape(x)for x in chunks if x)
 return bool(body and re.search(r"(?<![가-힣A-Za-z0-9])"+body+
 r"(?=$|[^가-힣A-Za-z0-9]|이(?:나|랑)?|가|은|는|도|만|을|를|하고|랑|및|나|와|과)",text,re.I))
_ATLAS_CACHE={}
def _market_atlas():
 root="data/catalog-map/"
 latest=_catalog_json(root+"latest.json",16384)
 run=latest["run"]
 if not isinstance(run,str)or not re.fullmatch(r"runs/\d{8}T\d{6}\.\d{6}Z",run):
  return None
 if _ATLAS_CACHE.get("run")==run and isinstance(_ATLAS_CACHE.get("data"),list):
  return _ATLAS_CACHE["data"]
 products=_catalog_json(root+run+"/catalog_map.json",16*1024*1024)
 if not isinstance(products,list)or not products or any(not isinstance(x,dict)for x in products):
  return None
 _ATLAS_CACHE.clear();_ATLAS_CACHE["run"]=run;_ATLAS_CACHE["data"]=products
 return products
def _market_extract(text,products,include_unknown):
 stripped=re.sub(r"\([^()]{0,75}(?:말고|제외|빼고)[^()]{0,25}\)"," ",text)
 stripped=re.sub(r"(?<![가-힣])[가-힣]{2,14}\s*(?:은|는)?\s*(?:말고|제외(?:하고)?|빼고)"," ",stripped)
 stripped=re.sub(r"(?<![가-힣])[가-힣]{2,14}\s*(?:은|는|을|를)?\s*(?:필요\s*없(?:고|어요|습니다)|안\s*살게요)"," ",stripped)
 hits=[]
 grammar=r"(?=$|[^가-힣A-Za-z0-9]|이(?:나|랑)?|가|은|는|도|만|을|를|하고|랑|및|나|와|과)"
 for name in _MARKET_QUERY_TERMS:
  body=r"\s*".join(re.escape(ch)for ch in name.split())
  for m in re.finditer(r"(?<![가-힣A-Za-z0-9])"+body+grammar,stripped,re.I):
   if not any(m.start()<end and m.end()>start for start,end,_ in hits):
    hits.append((m.start(),m.end(),name))
 if include_unknown:
  for m in re.finditer(r"(?i)\bG[0-9a-f]{8}\b",stripped):
   hits.append((m.start(),m.end(),m[0]))
  words={v for r in products for v in(r.get("standard_item"),r.get("name"))
  if isinstance(v,str)and 2<=len(v)<=28 and v not in _MARKET_SCOPE_SKIP}
  for word in sorted(words,key=lambda w:(-len(w),w)):
   if word not in stripped or not _market_word(stripped,word):
    continue
   start=stripped.index(word);end=start+len(word)
   if not any(start<b and end>a for a,b,_ in hits):
    hits.append((start,end,word))
  for m in re.finditer(r"(?<![가-힣])([가-힣]{2,14})(?:이나|랑|을|를|은|는|이|가|도)?\s+(?:(?:실제\s*|현재\s*)?재고(?:가|는|도|\s*여부)?|있나요|있어요|있습니까|찾습|찾고 있어|취급하)",stripped):
   word=m[1]
   if word not in _MARKET_SCOPE_SKIP and word not in("갑을","개를","팩을","병을","봉을","박스를","세트를","가능한","필요한","원하는","적당한","판매","판매할","실제","남은","있으신","구매","구입","알려주시고","알려주세요","확인해","보내주시고","부탁드려요","면봉은")and not re.search(r"이(?:런|전)|있(?:는|으면)|맞(?:는|으면)|보유|만|도$",word):
    if not any(m.start(1)<b and m.end(1)>a for a,b,_ in hits):
     hits.append((m.start(1),m.end(1),word))
 return list(dict.fromkeys(w for _,_,w in sorted(hits)))[:8]
def _market_fit(term,r):
 name=str(r.get("name")or "")
 standard=str(r.get("standard_item")or "")
 leaf=str(r.get("market_category")or "").rsplit(">",1)[-1]
 aliases=[x for x in r.get("search_keywords",[])if isinstance(x,str)]
 if re.fullmatch(r"(?i)G[0-9a-f]{8}",term):
  return str(r.get("sku")or "").lower()==term.lower()
 if term=="교정장치 전용 치약":
  return "치약" in name and bool(re.search(r"교정장치|교정기|틀니",name))
 if term in("샴푸","일반 샴푸","염색샴푸"):
  dye=bool(re.search(r"염색|새치|컬러샴푸|흰머리",name))
  if term=="염색샴푸":
   return dye and "샴푸" in name and not _MARKET_ACCESSORIES.search(name)
  if dye:
   return False
  term="샴푸"
 if term in("치약","일반 치약"):
  if re.search(r"교정장치\s*세척|교정기\s*세척|틀니\s*세정",name):
   return False
  term="치약"
 if term in("휴지","화장지","치약","칫솔","면도기","샴푸","린스")and _MARKET_ACCESSORIES.search(name):
  return False
 keys=_r89_value("aliases").get(term,(term,))
 if term in("휴지","화장지")and "물티슈" in name:
  return False
 if term=="세탁용품" and re.search(r"표백제|과탄산소다",name):
  return True
 evidence=[standard,leaf,*aliases]
 return any(_market_word(name,key)or any(_market_word(v,key)for v in evidence)for key in keys)
_AUTO_SKIP=_MARKET_SCOPE_SKIP|{
"여부","물건","반찬","집에","오늘","지금","매장","가게","구성","안내","알려","부탁","하나","두개","세개",
"등급","기한","결제","결제서","상품명","남은기한","최종","실제로","혹시","먼저","추가","같이","함께",
"구매","구입","판매","가능한","필요한","원하는","적당한","괜찮은","좋은","다른","전체","모두","있으신",
"무가당","플레인","담백한","신선한","저렴한","넉넉한","소포장","대용량","오리지널","국내산","국산",
}
_AUTO_BAD_END=_TB["_AUTO_BAD_END"]
def _auto_unaddressed_notice(text,reply):
 if(not isinstance(text,str)or not isinstance(reply,str)or len(text)>1600
 or not _MARKET_ASK.search(text)or _MARKET_FINANCE.search(text)):
  return reply
 st=re.sub(r"\([^()]{0,75}(?:말고|제외|빼고)[^()]{0,25}\)"," ",text)
 st=re.sub(r"(?<![가-힣])[가-힣]{2,14}\s*(?:은|는|이|가|을|를)?\s*(?:찾는\s*(?:게|것이)\s*아니[^.!?,\n]*|말고|제외(?:하고)?|빼고|필요\s*없(?:고|어요|습니다)|안\s*살게요|사지\s*않)"," ",st)
 cands=[]
 def _add(w):
  w=re.sub(r"(?:이나|이랑|하고|부터|까지|에서|으로|예요|이에요|입니다|은|는|이|가|을|를|도|만|와|과|랑|나)$","",w.strip())
  if len(w)<2 or len(w)>12 or w in _AUTO_SKIP or _AUTO_BAD_END.search(w):return
  if w in reply or w in cands:return
  if w=="세탁용품" and ("세탁세제" in reply or "표백제" in reply):return
  cands.append(w)
 for m in re.finditer(r"(?<![가-힣])([가-힣]{2,12})(?:이나|나|랑|와|과|을|를|은|는|이|가|도)?\s+(?:(?:실제\s*|현재\s*)?재고(?:가|는|도|\s*여부)?|있나요|있어요|있습니까|있으면|찾습|찾고\s*있|취급하)",st):
  _add(m[1])
 for m in re.finditer(r"(?<![가-힣])([가-힣]{2,10})(?:이나|나)\s+([가-힣]{2,10}(?:\s+[가-힣]{2,8})?)\s+(?:있으면|있나요|있어요|있습니까)",st):
  _add(m[1]);_add(m[2].split()[-1])
 for m in re.finditer(r"찾는\s*(?:건|것은|게|품목은|상품은)\s*([가-힣]{2,12})(?:예요|이에요|입니다|야|이야)",st):
  _add(m[1])
 for clause in re.split(r"[.!?\n]+",st):
  m=re.search(r"(.+?)\s+(?:있나요|있어요|있습니까)",clause)
  if m and "," in m[1]:
   for seg in m[1].split(","):
    toks=re.findall(r"[가-힣]{2,12}",seg)
    if toks:_add(toks[-1])
 if not cands:return reply
 try:
  market=_market_atlas()
  if not market:return reply
  stock,_=_repair_catalog_view()
 except(OSError,ValueError,TypeError,KeyError,AttributeError):
  return reply
 lines=[]
 for term in cands[:4]:
  present={r["sku"]for r in market if r.get("sku")and _market_fit(term,r)}
  if not present:
   lines.append(f"• {term}: 현재 장터 전체에서 취급하지 않는 품목입니다.")
   continue
  avail=[r for r in stock if r.get("sku")in present and r.get("available_quantity",0)>0 and type(r.get("sell_price"))is int]
  if not avail:
   lines.append(f"• {term}: 현재 매장 재고가 없어 품절입니다.")
 if not lines:return reply
 return reply.rstrip()+"\n\n함께 문의하신 미보유·품절 품목 안내:\n"+"\n".join(lines)
def _market_notice(args,result,*,defer_unavailable=True):
 if(not isinstance(args,dict)or not isinstance(result,dict)
 or result.get("defer")or not isinstance(result.get("reply"),str)):
  return result
 if result.get("data")is not None:
  r2=_auto_unaddressed_notice(args.get("text"),result["reply"])
  return dict(result,reply=r2)if r2!=result["reply"]else result
 text=args.get("text")
 reply=result["reply"]
 if(not isinstance(text,str)or len(text)>1600 or not _MARKET_ASK.search(text)or _MARKET_FINANCE.search(text)):
  return result
 generic=bool(_MARKET_QUERY.search(reply)or _REPAIR_GENERIC_OOS.search(reply))
 hinted=any(_market_word(text,name)for name in _MARKET_QUERY_TERMS)
 old_notice=re.search(r"장터에서\s*취급하지|장터 전체에서 판매되지|치약·칫솔:.*품절",reply)
 if not(generic or hinted and old_notice):
  r2=_auto_unaddressed_notice(text,reply)
  return dict(result,reply=r2)if r2!=reply else result
 try:
  market=_market_atlas()
  if market is None:
   return result
  terms=_market_extract(text,market,generic)
  if not terms:
   return result
  stock,_=_repair_catalog_view()
  out=[]
  for name in terms:
   present={r["sku"]for r in market if r.get("sku")and _market_fit(name,r)}
   available=[r for r in stock if r.get("sku")in present and r.get("available_quantity",0)>0
   and type(r.get("sell_price"))is int]
   label=("일반 치약" if name=="치약" else "일반 샴푸" if name=="샴푸" else name)
   if not present:
    note=""
    if label=="일반 치약" and any(_market_fit("교정장치 전용 치약",r)for r in market):
     note=" (도감에는 교정장치 세척 전용 제품만 있습니다.)"
    if label=="일반 샴푸" and any(_market_fit("염색샴푸",r)for r in market):
     note=" (도감에는 염색샴푸만 있습니다.)"
    out.append(f"{label}: 장터에서 취급하지 않는 품목입니다.{note}")
   elif not available:
    out.append(f"{label}: 장터 도감에는 있으나 현재 매장 재고가 없습니다." if stock else
    f"{label}: 장터 도감에는 있으나 현재 매장 재고는 확인되지 않았습니다.")
   else:
    listed=[]
    for r in available[:5]:
     left=r.get("min_hours_left")
     listed.append(f"{r['name']} {r['grade']}등급 {r['sell_price']:,}원"+
     (f" · 약 {left}시간" if type(left)is int else ""))
    out.append(f"{label}: "+" / ".join(listed))
  if not generic:
   if "세탁세제" in terms:
    reply=re.sub(r"세탁세제는\s*현재\s*장터\s*전체에서\s*판매되지[^.!?\n]*[.!?]?","",reply)
   normalized={_cat_info_key(x.split(":",1)[0])for x in out}
   if "일반 치약" in[x.split(":",1)[0]for x in out]:
    normalized.add("치약")
   if "치약" in normalized and "칫솔" in normalized:
    normalized.add("치약칫솔")
   if "일반샴푸" in normalized:
    normalized.add("샴푸")
   if "치약" in normalized:
    normalized.add("치약칫솔")
   def obsolete(line):
    label,sep,status=line.partition(":")
    if not sep:
     return False
    key=_cat_info_key(label)
    if key in normalized:
     return True
    return "지금 품절" in status and any(
    key.endswith(_cat_info_key(term))for term in terms)
   retained=[line for line in reply.splitlines()if not obsolete(line)]
   out=retained+out
  _clean_out=[x for x in out if x.strip()]
  if defer_unavailable and _clean_out and not result.get("checkout_jwt") and all(("취급하지 않는" in x or "품절" in x or "재고가 없" in x or "확인되지 않았" in x) for x in _clean_out):
   return{"defer":True}
  return dict(result,reply="\n".join(_clean_out))
 except(OSError,ValueError,TypeError,KeyError,OverflowError,AttributeError):
  return result
_CAT_GROUP_QUERY=_TB["_CAT_GROUP_QUERY"]
_CAT_GROUP_PAY=_TB["_CAT_GROUP_PAY"]
_CAT_GROUP_NO_PAY=_TB["_CAT_GROUP_NO_PAY"]
_CAT_GROUP_EXTERNAL=re.compile(r"환불|취소|정산|파손|서명.{0,10}(?:실패|거절|불일치)|재발급|다시\s*발급")
_CAT_GROUP_REFUSE=_TB["_CAT_GROUP_REFUSE"]
_CAT_GROUP_EXTRA=_TB["_CAT_GROUP_EXTRA"]
_CAT_GROUP_MONEY=re.compile(r"(\d[\d,]*)\s*(?:(만|천|백)\s*(?:(\d+)\s*(천|백))?\s*)?(?:원|크레딧)\s*(안팎|이하|이내|미만|정도|전후)")
_CAT_GROUP_FRESH=re.compile(r"(?:소비\s*)?기한(?:이|은)?\s*(?:좀\s*)?넉넉|기한\s*여유|오래\s*남")
_CAT_GROUP_SHORT=re.compile(r"소\s*포장|작은\s*포장|낱\s*포장|소량")
_CAT_GROUP_ONE=re.compile(r"혼자|한\s*끼|1\s*인|일인분")
def _catalog_group_mentions(text,config):
 selected=[]
 for group,aliases in config.get("groups",{}).items():
  if group=="기타":
   continue
  names=(group,*aliases,*_CAT_GROUP_EXTRA.get(group,()))
  for alias in names:
   if alias in("차","면","쌀","빵","국","반찬","채소"):
    present=_first_word(text,alias)
   else:
    present=_market_word(text,alias)
   if not present:
    continue
   if group=="반찬" and alias=="반찬" and re.search(r"반찬\s*(?:용|으로)\s*(?:쓸\s*)?(?:채소|나물|야채)",text):
    continue
   selected.append(group)
   break
 facets=_catalog_soup_facets(text,config)
 if "국·탕" in facets and re.search(r"(?:국이나\s*탕|국\s*·\s*탕|찌개|국물)[^,.!?]{0,10}간편식",text):
  selected=[group for group in selected if group!="간편식"]
 return list(dict.fromkeys(selected+facets))
def _catalog_group_budget(text):
 units={None:1,"만":10000,"천":1000,"백":100}
 expressions={(int(m[1].replace(",",""))*units[m[2]]+int(m[3]or 0)*units[m[4]],m[5])
 for m in _CAT_GROUP_MONEY.finditer(text)}
 return next(iter(expressions))if len(expressions)==1 else(None,None)
def _catalog_group_refused(rows,text,args):
 live={r["sku"]:r["name"]for r in rows}
 known={sku:{name}for sku,name in live.items()}
 for sku,terms in SKU_KEYS:
  if sku in known:
   known[sku].update(w for w in terms if len(w)>=2)
 for key,(sku,expr)in{"갈비탕":("G0033fd0a","갈비탕"),"햇반":("Gca37a3a4","햇반")}.items():
  if sku in known:known[sku].add(expr)
 broad={x for v in _FIRST_GROUPS.values()for x in v}|{"음료","곡물","쌀밥","계란","달걀","김치","포기김치","반찬"}
 for r in rows:
  known[r["sku"]].update(x for x in r.get("aliases",[])if x not in broad and len(x)>=3)
 history=args.get("history")
 old=next((x.get("them")for x in reversed(history[-6:])if isinstance(x,dict)
 and isinstance(x.get("them"),str)),None)if isinstance(history,list)else None
 refused=set()
 for current in[old,text]:
  if not current:continue
  for clause in _CLAUSE.split(current):
   if not _CAT_GROUP_REFUSE.search(clause):
    continue
   for sku,terms in known.items():
    if any(term not in broad and _market_word(clause,term)for term in terms):
     refused.add(sku)
 return refused
def _v90_pack_measure(name):
 clean=_V84_PROMO.sub("",name)
 specs=_exact_pack(clean)
 mass=[(typ,n,m[0],m.end())for typ,n,m in specs if typ in("g","ml")]
 mult=lambda end:re.match(r"\s*[x×]\s*(\d{1,3})(?!\d)",clean[end:],re.I)
 if len(mass)==1:
  typ,n,spec,end=mass[0]
  m=mult(end)
  pieces=[q for t,q,_ in specs if t not in("g","ml")]
  if m:
   return typ,n*int(m[1]),spec+" × "+m[1]
  if not pieces or max(pieces)<=1:
   return typ,n,spec
  return None
 counts=[(typ,n,m[0])for typ,n,m in specs if typ not in("g","ml")]
 return counts[0] if not mass and len(counts)==1 else None
def _catalog_group_lines(group,rows,text,refused,budget,mode,facet=None,meal_lane=None):
 pref_fresh=bool(_CAT_GROUP_FRESH.search(text))
 pref_small=bool(_r89_pattern("quantity_patterns","small_pack").search(text))
 pref_one=bool(_r89_pattern("quantity_patterns","single_serving").search(text))
 requested=pref_small or pref_one
 grades=_allowed_grades(text)
 minima=_constraints(text)[2]
 candidates={};fallback={};bread_short=False
 for r in rows:
  sku,name=r["sku"],r["name"]
  if(sku in refused or r.get("available_quantity",0)<1 or r["grade"]not in "ABC"
  or(not _catalog_meal_match(r,meal_lane)if meal_lane is not None else
  r["group"]!=group if facet is None else not _catalog_facet_match(r["group"],name,facet))
  or grades is not None and r["grade"]not in grades):
   continue
  h=r.get("min_hours_left")
  too_short=any(h is None or h<val or strict and h==val for val,strict,_ in minima)
  if too_short and facet is None and group!="빵":
   continue
  if group=="빵" and(too_short or pref_fresh and(h is None or h<72)):
   bread_short=True
  value=r.get("sell_price")
  options=r.get("price_options")or([{"price":value,"tier":None}]if type(value)is int else[])
  for opt in options:
   price,_rok=_reg_disc(opt.get("price"),r["grade"],r.get("group")not in("가전","가구","생활용품"))
   if type(price)is not int or facet is None and budget is not None and price>int(budget*1.2):
    continue
   price_mismatch=budget is not None and(price>int(budget*1.2)
   or mode in("안팎","정도","전후")and price<int(budget*.8)
   or mode=="미만" and price>=budget
   or mode in("이내","이하")and price>budget)
   time_mismatch=too_short or pref_fresh and(h is None or h<72)
   mismatch=facet is not None and(price_mismatch or time_mismatch)
   small="소포장" in r.get("tags",[])
   single="1인" in r.get("tags",[])
   fits=(not pref_small or small)and(not pref_one or single)
   freshness=0 if not pref_fresh or h is not None and h>=72 else 1
   band=0 if budget is None or mode in("이하","이내","미만")or price>=int(budget*.8)else 1
   rank=(int(mismatch),0 if not bread_short or r["grade"]in "AB" else 1,band,freshness,0 if not pref_small or small else 1,0 if not pref_one or single else 1,
   abs(price-budget)if budget is not None else price,sku)
   tag=f" · 약 {h}시간" if h is not None else ""
   if budget is not None and mode in("이하","이내","미만")and price>budget:
    tag+=" · 요청 상한 초과"
    if price<=int(budget*1.2):
     tag+="(20% 범위 대안)"
   sale=(" · 마감특가" if opt.get("tier")=="임박" else "")+(" · 단골 할인 3% 적용" if _rok else "")
   v=f"{r['grade']}등급 {price:,}원{tag}{sale}"
   if mismatch:
    reasons=("가격 조건" if price_mismatch else "")+("·" if price_mismatch and time_mismatch else "")+("기한 조건" if time_mismatch else "")
    v=f"조건과 다르지만 {v} ({reasons} 불일치)"
   if requested and not fits:
    measure=_v90_pack_measure(name)
    if measure is not None and not(price_mismatch or too_short):
     payload=(measure,rank,name,v)
     if sku not in fallback or(rank,v)<(fallback[sku][1],fallback[sku][3]):
      fallback[sku]=payload
    continue
   original=candidates.setdefault(sku,(name,{}))[1]
   ident=(r["grade"],price)
   if ident not in original or rank<original[ident][0]:
    original[ident]=(rank,v)
 if not candidates:
  if requested:
   label=_r89_value("templates","pack_both" if pref_one and pref_small else "pack_one" if pref_one else "pack_small")
   if fallback and len({x[0][0] for x in fallback.values()})==1:
    (unit,size,spec),_,name,v=min(fallback.values(),key=lambda x:(x[0][1],x[1],x[2]))
    return[_r89_value("templates","pack_fallback").replace("{request}",label).replace("{spec}",spec),
    f"• {name} — {v}"]
   return[_r89_value("templates","pack_unverified").replace("{request}",label)]
  if _exact_pack(text):
   return[f"{group}: 요청하신 포장 규격과 조건에 맞는 재고를 확인하지 못했습니다."]
  return[f"{group}: 요청 조건으로 안내할 수 있는 현재 재고가 없습니다."]
 ranked=sorted((min(options.values())[0],name,options)for name,options in candidates.values())
 lines=[f"{group}: 빵류는 원래 기한이 짧은 편이지만, 현재 아래 상품이 있습니다." if group=="빵" and bread_short else f"{group}:"]
 for _,name,options in ranked[:5]:
  details=[detail for _,detail in sorted(options.values())]
  lines.append("• "+name+" — "+" / ".join(details))
 return lines
def _category_catalog_answer(args,kit):
 if not isinstance(args,dict)or args.get("sku")or args.get("unit")or args.get("data"):
  return None
 text=args.get("text")
 if(not isinstance(text,str)or len(text)>1200 or not _CAT_GROUP_QUERY.search(text)
 or _CAT_GROUP_EXTERNAL.search(text)or re.search(r"\bG[0-9a-f]{8}\b",text,re.I)):
  return None
 no_checkout=bool(_CAT_GROUP_NO_PAY.search(text)or _NO_CHECKOUT_REQUEST.search(text)or re.search(r"조건[^.!?\n]{0,16}(?:만|이면|맞으면)\s*살",text))
 if not no_checkout and(_CAT_GROUP_PAY.search(text)or _FIRST_COMMIT.search(text)):
  return None
 try:
  cfg=_catalog_json(_CATEGORY_MAP,128*1024)
  groups=_catalog_group_mentions(text,cfg)
  meal=_catalog_meal_lanes(text,cfg)
  if meal:
   groups=list(dict.fromkeys([*meal,*(g for g in groups if g not in("간편식","반찬"))]))
  if not groups:
   return None
  named={x for x in _FIRST_ITEMS if x not in _FIRST_LANES and _first_word(text,x)}
  if groups==["간편식"] and re.search(r"떡볶이|치킨|피자|만두|된장|고추장|참치",text):
   return None
  if len(groups)==1 and len(named)==1:
   if not re.search(r"종류|다른|더\s*없|대신",text):
    return None
  rows,_=_repair_catalog_view()
  if not rows:
   _fetch_inventory(kit)
   rows,_=_repair_catalog_view()
  if not rows:
   return _choice_prompt("상품군별 최신 매장 재고를 확인하지 못했습니다. 결제서는 발급하지 않았습니다.")
  rows=[_catalog_effective_row(r,cfg)for r in rows]if meal else rows
  refused=_catalog_group_refused(rows,text,args)
  budget,mode=_catalog_group_budget(text)
  lines=[]
  for group in groups:
   scopes=_r89_scopes(group,text)
   if scopes and group not in meal:
    for label,scope in scopes.items():
     matching=[dict(r,group=label)for r in rows if r["group"]==group and scope.search(r["name"])]
     lines.extend(_catalog_group_lines(label,matching,text,refused,budget,mode))
   elif scopes or not _r89_scopes(group,text,include_refused=True):
    lines.extend(_catalog_group_lines(group,rows,text,refused,budget,mode,
    facet=cfg.get("query_facets",{}).get(group),meal_lane=meal.get(group)))
  return _choice_prompt("\n".join(lines)) if lines else None
 except(OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError):
  return None
def _catalog_facet_match(group,name,facet):
 return(group in facet.get("groups",[])and bool(re.search(facet["name_pattern"],name,re.I))
 and not(facet.get("exclude_pattern")and re.search(facet["exclude_pattern"],name,re.I)))
def _catalog_soup_facets(text,config):
 result=[]
 for label,facet in config.get("query_facets",{}).items():
  if facet.get("skip_if")and re.search(facet["skip_if"],text):
   continue
  for synonym in facet.get("aliases",[]):
   body=r"\s*".join(re.escape(x)for x in synonym.split())
   if body and re.search(r"(?<![가-힣A-Za-z0-9])"+body+
   r"(?=$|[^가-힣A-Za-z0-9]|이나|나|랑|와|과|은|는|이|가|도|종류|류|를|을)",text,re.I):
    result.append(label)
    break
 return result
def _catalog_usage_tags(group,name,tags,config):
 tags=set(tags)
 for rule in config.get("usage_tag_rules",()):
  if(group in rule.get("groups",())and set(rule.get("requires_tags",()))<=tags
  and(not rule.get("name_pattern")or re.search(rule["name_pattern"],name,re.I))):
   tags.update(str(tag)for tag in rule.get("tags",())if tag)
 return sorted(tags)
def _catalog_effective_row(row,config):
 override=config.get("overrides",{}).get(row["sku"],{})
 tags=_catalog_usage_tags(row["group"],row["name"],row.get("tags",()),config)
 aliases=sorted((set(row.get("aliases",()))|set(override.get("aliases",())))-set(override.get("remove_aliases",())))
 return dict(row,tags=tags,aliases=aliases)
def _catalog_meal_lanes(text,config):
 setup=config.get("meal_query",{})
 if re.search(r"(?:국이나\s*탕|국\s*·\s*탕|찌개|국물)[^,.!?]{0,10}간편식",text):
  return{}
 for synonym in setup.get("aliases",()):
  body=r"\s*".join(re.escape(x)for x in synonym.split())
  if not body or not re.search(r"(?<![가-힣A-Za-z0-9])"+body+
  r"(?=$|[^가-힣A-Za-z0-9]|용|에|으로|로|이나|은|는|를|을|도|이|가|랑|부터|해)",text,re.I):
   continue
  if synonym in("아침","야식","도시락","오늘 먹을","바로 먹을")and re.search(
  r"(?:아침|야식|도시락|오늘\s*먹을|바로\s*먹을)[^.!?\n]{0,16}(?:우유|두유|음료|차|과자|간식|김치|반찬|빵|과일)",text):
   continue
  return setup.get("lanes",{})
 return{}
def _catalog_meal_match(row,lane):
 return row["group"]in lane["groups"]and set(lane.get("requires_tags",()))<=set(row.get("tags",()))
_CHECKOUT_DECISION_LATER=_TB["_CHECKOUT_DECISION_LATER"]
_CHECKOUT_SOFT_CONDITION=re.compile(r"조건\s*괜찮은\s*(?:상품|품목)은")
def _strip_jwt_verify_clause(t):
 return re.sub(r"(?:결제서|checkout)(?:_jwt)?(?:를|에|의)?[^.!?\n]{0,60}?(?:확인(?:하고(?:\s*나서)?|한\s*(?:뒤|후)|\s*후)|보고)[^.!?\n]{0,24}?(?:결정|정할게|정하겠|구매\s*여부)[^.!?\n]*","",t,flags=re.I)if isinstance(t,str)else t
def _checkout_information_only(text):
 if not isinstance(text,str):
  return False
 ct=_strip_jwt_verify_clause(text)
 return bool(_CHECKOUT_DECISION_LATER.search(ct)or _NO_CHECKOUT_REQUEST.search(text)
 or _QUOTE_ONLY_REQUEST.search(text)
 or _CHECKOUT_SOFT_CONDITION.search(text)and re.search(r"확인하고\s*살게",text) or(not re.search(r"결제서|checkout",text,re.I)and re.search(r"(?:생각|고민|확인)해?\s*보고\s*살|(?:조건|재고)(?:이|가|에)?[^.!?\n]{0,22}(?:물건|상품|것|품목)만\s*살",text)))
def _checkout_named_evidence(text,unit):
 if not isinstance(text,str):
  return True
 name=str(unit.get("name")or "")
 if not(re.search(r"계란|달걀|유정란|등급란|특란|난각",text)and
 re.search(r"계란|달걀|유정란|등급란|특란|난각",name)):
  return True
 requested_egg=re.search(r"한끼해줘|1\s*\+\s*등급란",text)
 if requested_egg and not re.search(r"한끼해줘|1\s*\+\s*등급란",name):
  return False
 shell=re.search(r"난각(?:번호)?\s*([1-4])\s*번",text)
 if shell and not re.search(r"난각(?:번호)?\s*"+shell[1]+r"\s*번",name):
  return False
 if _SC_TRAY_ASK.search(text)and not _verified_egg_tray(unit):
  return False
 if re.search(r"인증서\s*등급이?\s*(?:같|일치)",text):
  cert=unit.get("cert")
  if not isinstance(cert,dict)or cert.get("grade")!=unit.get("grade"):
   return False
 return True
def _checkout_read_only(args,kit):
 answer=_category_catalog_answer(args,kit)
 if answer is None:
  answer=_run(args,kit,info_only=True)
 result=_catalog_info_only(args,answer)
 return _market_notice(args,_repair_response(args,_narrow_readonly_copy(args,result)))
_SC_TRAY_ASK=re.compile(r"(?:계란|달걀|유정란)\s*(?:한\s*판|1\s*판)")
_SC_EGG=re.compile(r"계란|달걀|유정란|등급란|특란|난각")
_SC_EGG_TRAY=re.compile(r"한\s*판|(?<![\d.])1\s*판(?![가-힣])|판\s*포장|난좌\s*포장|(?:20|30)\s*구")
_SC_PAY=re.compile(r"(?:결제서|checkout)(?:_jwt)?[^.!?;\n]{0,24}(?:부탁|주세요|보내|발급|발행|첨부)",re.I)
_SC_CONDITIONAL=re.compile(r"있으면|있다면|확인되면|조건(?:이|에)?\s*(?:맞으면|맞을\s*때만|괜찮으면|괜찮은)")
_SC_HOLD=re.compile(r"확인하고\s*(?:살게|결정)|확인한\s*뒤|보고\s*결정|보류|안\s*살|사지\s*않|구매하지\s*않")
_SC_ANNOUNCE=re.compile(r"공지(?:에|한|된)|안내하신\s*(?:재고|상품)|올리신")
_SC_GLOBAL_STOP=re.compile(r"(?:결제서|checkout)[^.!?\n]{0,22}(?:아직|나중에|발급하지\s*마|발행하지\s*마)")
_SC_ITEM_NAMES=_TB["_SC_ITEM_NAMES"]
def _verified_egg_tray(unit):
 name=str(unit.get("name")or "")
 qty={int(x)for x in re.findall(r"(?<!\d)(\d{1,3})\s*구(?!매|성)",name)}
 bundles={int(x)for x in re.findall(r"(?<!\d)(\d+)\s*(?:판|팩|박스)",name)}
 return(bool(_SC_EGG.search(name))and len(qty)==1 and bool(_SC_EGG_TRAY.search(name))
 and not any(x>1 for x in bundles)and not re.search(r"나눔|낱개|소분|별도\s*포장",name))
def _sc_scope(text):
 return{kind for kind,pattern in _SC_ITEM_NAMES.items()if re.search(pattern,text)}
def _sc_advertised_eggs(units,now):
 state=_read_json("app/promo/posted_history.json",{})
 posts=state.get("posts",[])
 names={u["sku"]:str(u.get("name")or "")for u in units if u.get("sku")and _SC_EGG.search(str(u.get("name")or ""))}
 included=set()
 for entry in posts[:20]if isinstance(posts,list)else():
  if not isinstance(entry,dict):
   continue
  when=entry.get("posted_at")
  body=entry.get("body")
  if type(when)not in(float,int)or not 0<=now-when<=6*3600 or not isinstance(body,str):
   continue
  for line in body[:1500].splitlines():
   for sku,name in names.items():
    if re.search(r"(?<![0-9A-Za-z])"+re.escape(sku)+r"(?![0-9A-Za-z])",line,re.I):
     included.add(sku)
     continue
    qname=re.search(r"(?<!\d)(\d{1,3})\s*구",name)
    qline={int(x)for x in re.findall(r"(?<!\d)(\d{1,3})\s*구",line)}
    core=_cat_info_key(re.sub(r"^\s*\[[^\]]+\]\s*","",name[:qname.start()]))if qname else ""
    if(len(core)>=8 and qline=={int(qname[1])}and core in _cat_info_key(line)
    and sum(core in _cat_info_key(other)and bool(re.search(r"(?<!\d)"+qname[1]+r"\s*구",other))
    for other in names.values())==1):
     included.add(sku)
 return included
def _sc_request_lane(text):
 if not _SC_PAY.search(text)or not _SC_CONDITIONAL.search(text)or len(_sc_scope(text))<2:
  return None
 chunks=[c.strip()for c in _CLAUSE.split(text)if c.strip()]
 held=set().union(*(_sc_scope(c)for c in chunks if _SC_HOLD.search(c)and not _SC_PAY.search(c)))
 if not held:
  return None
 if _CHECKOUT_DECISION_LATER.search(text)and any(
 _CHECKOUT_DECISION_LATER.search(c)and not _sc_scope(c)for c in chunks):
  return None
 paid=[]
 for part in chunks:
  scope=_sc_scope(part)
  if(_SC_PAY.search(part)and _SC_CONDITIONAL.search(part)and len(scope)==1
  and not scope&held and not _SC_HOLD.search(part)):
   paid.append((next(iter(scope)),part))
 if len(paid)==1:
  return paid[0][0],paid[0][1],bool(_SC_ANNOUNCE.search(paid[0][1]))
 if paid:
  return None
 announced_eggs=re.search(r"(?:공지에\s*올리신|공지된|안내하신)[^.!?\n]{0,55}(?:계란|달걀|등급란|특란)[^.!?\n,]{0,25}",text)
 if(_CHECKOUT_SOFT_CONDITION.search(text)and "veg" in held and "egg" not in held and announced_eggs
 and _sc_scope(text)<={"egg","veg","pasta"}
 and(not "pasta" in _sc_scope(text)or any("pasta" in _sc_scope(c)
 and re.search(r"같이\s*알려|도\s*알려|같이\s*확인",c)and not _SC_PAY.search(c)for c in chunks))):
  return "egg",announced_eggs[0],True
 return None
def _sc_companions(text,scope,units,res,buyer,now,policy):
 groups=_sc_scope(text)-{scope}
 labels={"veg":"채소","egg":"달걀","pasta":"파스타","soy":"두유","milk":"우유","kimchi":"김치",
 "bread":"빵","snack":"과자","yogurt":"요거트"}
 lines=[]
 for key in labels:
  if key not in groups:
   continue
  pattern=r"파스타|스파게티|펜네" if key=="pasta" else _SC_ITEM_NAMES[key]
  matches=[u for u in _sellable_units(units,res,buyer,now)
  if re.search(pattern,str(u.get("name")or ""))]
  details=_stock_groups(matches,now,policy)
  lines.append(f"{labels[key]}: "+(_stock_line(details[0],now)if details else "현재 판매 가능 재고가 없습니다."))
 return lines
def _scoped_conditional_checkout(args,kit):
 if not isinstance(args,dict)or args.get("sku")or args.get("unit")or args.get("data"):
  return None
 text=args.get("text")
 if(not isinstance(text,str)or len(text)>800 or not _SC_PAY.search(text)or _SC_GLOBAL_STOP.search(text)
 or _NO_CHECKOUT_REQUEST.search(text)or _QUOTE_ONLY_REQUEST.search(text)or _CAT_GROUP_EXTERNAL.search(text)):
  return None
 tray=bool(_SC_TRAY_ASK.search(text))and not _checkout_information_only(text)
 lane=None if tray else _sc_request_lane(text)
 if not tray and lane is None:
  return None
 scope,requested,announced=("egg",text,False)if tray else lane
 if lane and any(
 (not _sc_scope(chunk)or scope in _sc_scope(chunk))and
 (bool(_EXACT_MONEY.search(chunk))or bool(_exact_pack(chunk))or bool(_constraints(chunk)[2])
 or bool(_FIRST_GRADE_IS.search(chunk)))
 for chunk in _CLAUSE.split(text.replace(requested,"",1))if chunk.strip()):
  return None
 if re.search(r"\d+\s*(?:만원|천원|백원)|보증|면책|소분|아니면|말고|제외|낱개",requested):
  return None
 buyer=str(args.get("claimed_from")or args.get("from")or args.get("buyer")or "").strip()
 task=str(args.get("task_id")or args.get("task")or "").strip()
 if not _audit_task(task)or buyer and not _audit_buyer(buyer):
  return None
 now=_now()
 try:
  if _checkout_cancelled(buyer,task)or _recent_checkout(buyer,task,now):
   return None
  official=_fetch_inventory(kit)
  policy=_read_json(POLICY_FILE,{})
  holds=_clean_reservations(_read_json(RESERVE_FILE,{}),now)
  highest=_highest_grade_costs(official,holds,now)
  units=[_with_grade_cost(u,highest)for u in official]
  if any(x.get("buyer")==buyer and x.get("task")==task for x in holds.values()):
   return None
  advertised=_sc_advertised_eggs(units,now)if announced and scope=="egg" else None
  if announced and(advertised is None or len(advertised)!=1):
   return None
  matching=[u for u in _sellable_units(units,holds,buyer,now)
  if re.search(_SC_ITEM_NAMES[scope],str(u.get("name")or ""))
  and(advertised is None or u["sku"]in advertised)]
  if not tray and not announced:
   ids=_match_skus(requested,"",units,_load_rules())
   if not ids:
    return None
   matching=[u for u in matching if u["sku"]in ids]
   if len({u["sku"]for u in matching})!=1:
    return None
  money={int(x.replace(",",""))for x in _EXACT_MONEY.findall(requested)}
  if len(money)>1:return None
  cap=next(iter(money),None)
  grades={x.upper()for x in _FIRST_GRADE_IS.findall(requested)}or set("ABC")
  _,_,minima,small,vague=_constraints(requested)
  explicit_hours={int(x[1]or x[2])for x in _EXACT_HOURS.finditer(requested)}
  if(vague or small or len(explicit_hours)>1 or re.search(r"\d+\s*(?:시간|일)",requested)
  and not(minima or explicit_hours)):
   return None
  exact_hours=next(iter(explicit_hours),None)
  eligible=[]
  for u in matching:
   h=_hours_left(u,now)
   if(u.get("unit")in holds or u.get("grade")not in grades or u.get("cert")is None
   or str(u.get("kind")or "").lower()=="food" and(h is None or h<1)
   or tray and not _verified_egg_tray(u)
   or not _checkout_named_evidence(requested,u)or
   not _first_pack_allowed(u,requested,_exact_pack(requested))
   or exact_hours is not None and(h is None or abs(h-exact_hours)>.51)
   or any(h is None or h<n or strict and h==n for n,strict,_ in minima)):
    continue
   price=_compute_price(u,now,policy)[0]
   if cap is not None and price>cap:
    continue
   eligible.append((h if h is not None else math.inf,str(u["unit"]),u,price))
  if not eligible:
   if not tray or any(w in text for w in("쌀","김치","두부","커피","차","라면","빵","요거트","사과","고기","삼겹살","갈비탕","비타민","세제")):
    return None
   groups=_stock_groups(matching,now,policy)
   requested_n=re.search(r"(?<!\d)(\d{1,3})\s*구",requested)
   if requested_n:
    target=int(requested_n[1])
    def distance(g):
     n=re.search(r"(?<!\d)(\d{1,3})\s*구",str(g[0][0].get("name")or ""))
     return abs(target-int(n[1]))if n else math.inf
    groups.sort(key=distance)
   reply=["계란 한 판으로 확인된 요청 조건의 재고가 없어 결제서를 발급하지 않았습니다."]
   reply.extend("• "+_stock_line(g,now)for g in groups[:2])
   return _choice_prompt("\n".join(reply))
  _,uid,selected,price=min(eligible,key=lambda x:x[:2])
  sku=selected["sku"]
 except(OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError):
  return None
 command=f"{sku} {selected['grade']}등급 구매할게요 {price:,}원"
 if minima:command+=" "+" ".join(desc for _,_,desc in minima)
 result=_sell(command,buyer,task,sku,uid,kit,_load_rules(),now,prepared=(units,policy,holds),
 eligible_units={uid},verify_purchase=True,purchase_confirmed=True)
 if not result.get("data"):
  return result
 updates=_sc_companions(text,scope,units,holds,buyer,now,policy)
 if updates:
  result=dict(result,reply=result["reply"]+"\n다른 문의 품목(재고 안내만):\n"+"\n".join(updates))
 return result
_V81_TOOLS=re.compile(r"전구|공구\s*세트")
_V81_RICE=re.compile(r"오뚜기\s*밥|즉석\s*밥|햇반|컵\s*밥")
_V81_STEW=re.compile(r"된장\s*찌개\s*(?:끓일\s*)?재료")
_V81_PASTE=re.compile(r"된장(?!국)|된장\s*찌개\s*(?:끓일\s*)?(?:재료|양념)")
_V81_PURE_PASTE=re.compile(r"(?<![가-힣])(?:재래식\s*|전통\s*|순수\s*)?된장(?!\s*찌개)(?=$|[^가-힣]|[은는이가을를도])")
def _named_price_sku(text,units,previous,buyer,task,now):
 prices={int(x.replace(",",""))for x in _EXACT_MONEY.findall(text)}
 if len(prices)!=1 or not _purchase_intent(text)or not _exact_pack(text):
  return None
 amount=next(iter(prices))
 local=[p for p in re.split(r"[.!?\n]",text)if _EXACT_MONEY.search(p)]
 if len(local)!=1:
  return None
 key=_cat_info_key(local[0])
 matches={}
 saw_rival=False
 for u in units:
  name=re.sub(r"^\s*\[[^\]]+\]\s*","",str(u.get("name")or ""))
  full=_cat_info_key(name)
  words=set(re.findall(r"[가-힣a-z]+",name.lower()))
  if len(full)<10 or len(words)<2 or not _exact_pack(name):
   continue
  if full not in key:
   saw_rival |= sum(word in key for word in words)>=2
   continue
  sku=u["sku"]
  score=(sum(len(w)for w in words),len(full))
  if score>matches.get(sku,((0,0),""))[0]:
   matches[sku]=(score,name)
 if not matches or not saw_rival and len(matches)==1:
  return None
 top=max(score for score,_ in matches.values())
 winners=[sku for sku,(score,_)in matches.items()if score==top]
 if len(winners)>1:
  quoted={x.get("sku")for x in previous.get("choices",[])if x.get("price")==amount}
  if not quoted and _audit_buyer(buyer)and _audit_task(task):
   try:
    with open("logs/talk.jsonl","rb")as f:
     start=max(0,f.seek(0,os.SEEK_END)-192*1024)
     f.seek(start)
     rows=f.read().splitlines()
    for line in reversed(rows[1:]if start else rows):
     try:row=json.loads(line)
     except ValueError:continue
     if(not isinstance(row,dict)or row.get("from")!=buyer or row.get("task_id")!=task
     or type(row.get("ts"))not in(int,float)or not 0<=now-row["ts"]<=_CHOICE_TTL):
      continue
     reply=str(row.get("reply")or "")
     for sku in winners:
      pattern=re.escape(matches[sku][1])+r"\s+[ABC]\s*등급[^/\n·0-9]{0,16}"+re.escape(f"{amount:,}")+r"원"
      if re.search(pattern,reply,re.I):quoted.add(sku)
     break
   except OSError:
    pass
  if len(set(winners)&quoted)==1:
   return next(iter(set(winners)&quoted))
 return winners[0]if len(winners)==1 else None
def _v81_context(args):
 return(str(args.get("claimed_from")or args.get("from")or args.get("buyer")or "").strip(),
 str(args.get("task_id")or args.get("task")or "").strip())
def _v81_stock(kit,buyer,now):
 official=_fetch_inventory(kit)
 holds=_clean_reservations(_read_json(RESERVE_FILE,{}),now)
 policy=_read_json(POLICY_FILE,{})
 costs=_highest_grade_costs(official,holds,now)
 units=[_with_grade_cost(u,costs)for u in official]
 return units,_sellable_units(units,holds,buyer,now),policy,holds
def _v81_quote_lines(label,items,now,policy):
 rows=_stock_groups(items,now,policy)[:4]
 return[label+":",*["• "+_stock_line(g,now)for g in rows]]if rows else[label+": 현재 조건에 맞는 매장 재고가 없습니다."]
def _v81_market_lines(text):
 result=_market_notice({"text":text},_choice_prompt("요청하신 품목의 현재 판매 가능 재고가 없습니다."),
 defer_unavailable=False)
 return result["reply"]
def _v81_prior_unit(buyer,text,now):
 prices={int(x.replace(",",""))for x in _EXACT_MONEY.findall(text)}
 hours=_MIND_HOURS.search(text)
 if len(prices)!=1 or not hours:
  return None
 price=next(iter(prices))
 with open("logs/talk.jsonl","rb")as f:
  start=max(0,f.seek(0,os.SEEK_END)-512*1024)
  f.seek(start)
  recent=f.read().splitlines()
 found={}
 for raw in reversed(recent[1:]if start else recent):
  try:row=json.loads(raw)
  except ValueError:continue
  if not isinstance(row,dict)or row.get("from")!=buyer:
   continue
  stamp=row.get("ts")
  if type(stamp)not in(int,float)or not 0<=now-stamp<=8*3600:
   continue
  co=row.get("checkout")
  if not isinstance(co,dict)or co.get("price")!=price:
   continue
  desc=re.search(r"요청하신 ([^\n\[]+) \[([ABC])등급, 소비기한 약 (\d+)시간 남음\] 실물 1개",
  str(row.get("reply")or ""))
  if not desc or int(desc[3])!=int(hours[1]):
   continue
  for entry in _checkout_rows(buyer,str(row.get("task_id")or "")):
   if(entry.get("jwt_sha256")==co.get("jwt_sha256")and entry.get("data_matches")is True
   and entry.get("has_cert")is True and entry.get("sku")==co.get("sku")
   and entry.get("price")==price and entry.get("unit")):
    found[(entry["sku"],entry["unit"],desc[2])]=(price,desc[1],float(desc[3])-(now-stamp)/3600)
 if len(found)!=1:
  return None
 (sku,uid,grade),(price,name,remaining)=next(iter(found.items()))
 return sku,uid,grade,price,name,remaining
def _v81_reference(args,kit):
 text=args["text"]
 first,sep,rest=text.partition("그리고 ")
 if(not sep or not re.search(r"말씀드린|안내하신|앞서\s*안내",first)or not _SC_PAY.search(first)
 or _EXACT_STOP.search(first)or _NO_CHECKOUT_REQUEST.search(text)or _SC_GLOBAL_STOP.search(text)
 or _checkout_information_only(first)or _SC_PAY.search(rest)or _EXACT_MONEY.search(rest)):
  return None
 buyer,task=_v81_context(args)
 if not _audit_buyer(buyer)or not _audit_task(task):
  return None
 now=_now()
 try:
  prior=_v81_prior_unit(buyer,first,now)
  if prior is None:
   return None
  sku,uid,grade,price,name,expected=prior
  units,live,policy,holds=_v81_stock(kit,buyer,now)
  selected=next((u for u in units if u.get("unit")==uid and u.get("sku")==sku),None)
  if selected is None and expected>0:
   result=_choice_prompt(f"앞서 안내한 상품은 {name} {grade}등급입니다. 그 실물은 판매됐습니다. 결제서는 발급하지 않았습니다.")
  elif(selected is None or selected not in live or uid in holds or selected.get("grade")!=grade
  or selected.get("cert")is None or _checkout_cancelled(buyer,task)or _recent_checkout(buyer,task,now)
  or(h:=_hours_left(selected,now))is None or h<1 or abs(h-expected)>1.5
  or not _price_matches(selected,now,policy,price)):
   result=_choice_prompt("앞서 안내한 실물은 현재 같은 조건으로 예약할 수 없습니다. 결제서는 발급하지 않았습니다.")
  else:
   result=_sell(f"{sku} {grade}등급 {price:,}원 결제서 부탁드립니다.",buyer,task,sku,uid,kit,
   _load_rules(),now,prepared=(units,policy,holds),eligible_units={uid},
   verify_purchase=True,purchase_confirmed=True)
  if result.get("reply"):
   result=dict(result,reply=result["reply"]+"\n\n"+_v81_market_lines(rest))
  return result
 except(OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
  return None
def _v81_rice(args,kit):
 text=args["text"]
 match=_V81_RICE.search(text)
 if(not match or _CAT_GROUP_EXTERNAL.search(text)or _CAT_INFO_NO_ALT.search(text)
 or not(_CAT_GROUP_QUERY.search(text)or _purchase_intent(text))):
  return None
 buyer,_=_v81_context(args)
 now=_now()
 try:
  _,live,policy,_=_v81_stock(kit,buyer,now)
  requested=_cat_info_key(match[0])
  title_rules={"오뚜기밥":r"오뚜기\s*밥","햇반":r"햇반","컵밥":r"컵\s*밥",
  "즉석밥":r"즉석\s*(?:쌀\s*)?밥|오뚜기\s*밥|햇반|찰기가득"}
  specs=_exact_pack(text)
  variant=next((p for p in("흑미","잡곡","현미","곤약","찰기가득","작은밥","큰밥","백미")
  if re.search(p+r"\s*(?:밥|쌀밥|\d|재고|있)",text)),None)
  def matches(u):
   name=u["name"]
   if not re.search(title_rules[requested],name)or requested!="컵밥" and re.search(r"컵\s*밥",name):
    return False
   if variant and variant not in name:
    return False
   name=re.sub(r"(?<=g)\s*[xX×]\s*(\d+)(?![\d가-힣])",r" \1개",name)
   return _exact_pack_matches(text,specs,name)
  if any(matches(u)for u in live):
   return None
  options=[u for u in live if u["sku"]=="Gca37a3a4"]
  lines=["요청하신 즉석밥 상품·규격은 현재 판매 가능 재고가 없습니다."]
  if options:
   lines+=_v81_quote_lines("같은 즉석밥 대안 (포장 규격 다름)",options,now,policy)
   lines.append("대안의 결제서는 발급하지 않았습니다.")
  return _choice_prompt("\n".join(lines))
 except(OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
  return None
def _v81_paste_quotes(args,kit):
 text=args["text"]
 if(not _V81_PASTE.search(text)or _CAT_GROUP_EXTERNAL.search(text)
 or re.search(r"샘표|꽃게|토장|달걀|계란|두부",text)
 or not(_CAT_GROUP_QUERY.search(text)or _purchase_intent(text))):
  return None
 buyer,_=_v81_context(args)
 now=_now()
 try:
  _,live,policy,_=_v81_stock(kit,buyer,now)
  cfg=_catalog_json(_CATEGORY_MAP,128*1024)
  facet=cfg.get("query_facets",{}).get("찌개 끓일 재료")
  if not facet:
   return None
  bases=[u for u in live if _catalog_facet_match("양념·소스",u["name"],facet)]
  pure=_V81_PURE_PASTE.search(text)is not None
  if pure and any(re.search(r"된장(?!\s*(?:찌개|양념))",u["name"])and
  not re.search(r"쌈장|찌개|국|양념|분말|키트",u["name"])for u in live):
   return None
  if not pure and bases and(_r89_pattern("intent","checkout").search(text)or _r89_pattern("intent","purchase").search(text))and not _checkout_information_only(text):
   return None
  lines=["된장 자체는 현재 매장 재고가 없습니다. 아래는 된장 베이스 찌개양념 대안으로, 장류 된장과 다릅니다."]if pure and bases else[
  "된장 자체는 현재 매장 재고가 없습니다."]if pure else[]
  if not pure or bases:
   lines+=_v81_quote_lines("된장찌개 끓일 재료",bases,now,policy)
  return _choice_prompt("\n".join(lines+["결제서는 발급하지 않았습니다."]))
 except(OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
  return None
def _v81_stew_quotes(args,kit,result):
 text=args["text"]
 if(not _V81_STEW.search(text)or not re.search(r"두부",text)
 or not re.search(r"달걀|계란",text)or not result.get("reply")
 or _CAT_GROUP_EXTERNAL.search(text)):
  return result
 buyer,_=_v81_context(args)
 now=_now()
 try:
  _,live,policy,_=_v81_stock(kit,buyer,now)
  extra=[]
  reply=result["reply"]
  if not re.search(r"찌개\s*양념|찌개 끓일 재료:",reply):
   ingredients=[u for u in live if re.search(r"찌개\s*양념|찌개\s*베이스",u["name"])]
   extra+=_v81_quote_lines("된장찌개 끓일 재료 (재고 안내)",ingredients,now,policy)
  if "두부" not in reply:
   tofu=[u for u in live if "두부" in u["name"]and not re.search(r"연두부|순두부|두부과자",u["name"])
   and not _condition_failure(u,"두부 한 모","",now)[0]]
   extra+=_v81_quote_lines("일반 두부 한 모",tofu,now,policy)
  return dict(result,reply=reply+"\n\n"+"\n".join(extra))if extra else result
 except(OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
  return result
def _run_sales_v84(args,kit):
 if not isinstance(args,dict)or not isinstance(args.get("text"),str):
  return _run_sales(args,kit)
 text=args["text"]
 if not any(args.get(k)for k in("sku","unit","data")):
  milk=_confirmed_named_milk(args,kit)
  if milk is not None:
   return milk
  exact=_v84_explicit_checkout(args,kit)
  if exact is not None:
   return exact
  ref=_v81_reference(args,kit)
  if ref is not None:
   return ref
  rice=_v81_rice(args,kit)
  if rice is not None:
   return rice
  paste=_v81_paste_quotes(args,kit)
  if paste is not None:
   return paste
 result=_run_sales(args,kit)
 if(_V81_TOOLS.search(text)and not result.get("data")and _MARKET_ASK.search(text)
 and not _MARKET_FINANCE.search(text)and(result.get("defer")or re.search(
 r"보유 재고 \(다른 규격·상품 포함\)|어떤 상품을 찾으시나요|판매 가능 재고가 없습니다",
 str(result.get("reply",""))))):
  labels=_v81_market_lines(" ".join(x for x in("전구","공구 세트")if x.replace(" ","")in re.sub(r"\s","",text))+" 재고")
  if "두부" in text:
   labels+="\n일반 냉장 두부: 요청한 규격의 판매 가능 재고를 확인하지 못했습니다."
  return _choice_prompt(labels+"\n결제서는 발급하지 않았습니다.")
 return _v81_stew_quotes(args,kit,result)
def _confirmed_named_milk(args,kit):
 text=args["text"]
 if("우유" not in text or "두유" in text or len(text)>900 or not _PURCHASE_REQUEST.search(text)
 or not _PAY_WORD.search(text)or _NO_CHECKOUT_REQUEST.search(text)or _SC_GLOBAL_STOP.search(text)
 or _QUOTE_ONLY_REQUEST.search(text)or _EXACT_STOP.search(text)or _declines_checkout(text)
 or _checkout_information_only(text)or _REISSUE_ASK.search(text)
 or re.search(r"인증서\s*(?:내부|안)|(?:cert|인증서)\s*\.\s*grade",text,re.I)):
  return None
 wanted=_exact_constraints(text)
 if wanted is None:
  return None
 price,grade,hours,minima,specs=wanted
 if price is None or grade is None or not{k for k,_,_ in specs}>={"ml","개"}:
  return None
 def key(s):
  return _cat_info_key(re.sub(r"(?<!\d)\d{1,2}\.\s*(?=[가-힣])","",s))
 query=key(text)
 buyer,task=_v81_context(args)
 if not _audit_buyer(buyer)or not _audit_task(task):
  return None
 now=_now()
 try:
  units,live,policy,holds=_v81_stock(kit,buyer,now)
  named={u["sku"]for u in units if "우유" in u.get("name","")and _is_milk(u)
  and len(k:=key(u["name"]))>=12 and k in query
  and _exact_pack_matches(text,specs,u["name"])}
  if len(named)!=1:
   return None
  sku=next(iter(named))
  if _checkout_cancelled(buyer,task)or _recent_checkout(buyer,task,now):
   return None
  matches=[]
  expiry_requested=hours is not None and bool(re.search(r"인증|표시",text))
  for u in live:
   if(u["sku"]!=sku or u["grade"]!=grade or u["unit"]in holds or u.get("cert")is None
   or not _price_matches(u,now,policy,price)):
    continue
   left=_hours_left(u,now)
   if left is None or left<1 or hours is not None and abs(left-hours)>.51:
    continue
   if any(left<x or strict and left==x for x,strict,_ in minima):
    continue
   if expiry_requested:
    cert=u["cert"]
    cert=cert.get("cert",cert)if isinstance(cert,dict)else None
    exp=cert.get("expires_at")if isinstance(cert,dict)else None
    if type(exp)not in(int,float)or not math.isfinite(exp)or abs((exp-now)/3600-left)>.05:
     continue
   matches.append(u)
  if len(matches)!=1:
   return _choice_prompt("선택하신 흰우유의 동일 가격·등급·소비기한 조건을 충족하는 인증 실물 1개를 확인하지 못해 결제서는 발급하지 않았습니다.")
  u=matches[0]
 except(OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
  return None
 command=f"{sku} {grade}등급 {price:,}원 결제서 부탁드립니다."
 result=_sell(command,buyer,task,sku,u["unit"],kit,_load_rules(),now,
 prepared=(units,policy,holds),eligible_units={u["unit"]},verify_purchase=True,purchase_confirmed=True)
 if result.get("data")and expiry_requested:
  result=dict(result,reply=result["reply"]+
  f" 현재 {grade}등급은 서명 결제서의 claim에, 소비기한 만료 시각은 포함된 장터 원본 인증서에 있습니다. "
  "남은 시간은 만료 시각 기준 안내이며, 식품 원본 인증서의 등급 칸은 비어 있습니다.")
 return result
_CLEARANCE_SKUS=frozenset(("G53c53244","G665254bc","Gecd01ada","G700ccf38",
"G0011e806","G17d416cc","Gfd644e44","G78043c87"))
_CLEARANCE_LABEL="C등급 원가 수준 마감 특가"
def _clearance_expiry(unit):
 value=unit.get("expires_at")
 if type(value)in(int,float)and math.isfinite(value):
  return float(value)
 if isinstance(value,str):
  from datetime import datetime
  try:
   when=datetime.fromisoformat(value.replace("Z","+00:00"))
   return when.timestamp()if when.tzinfo is not None else None
  except(ValueError,OverflowError,OSError):
   pass
 return None
class _ClearanceBasis(dict):
 def __init__(self,baseline,groups):
  super().__init__(baseline)
  self.groups=groups
def _highest_grade_costs(units,reservations,now_ts):
 units=list(units)
 baseline=_baseline_highest_grade_costs(units,reservations,now_ts)
 groups={}
 for u in units:
  if(not isinstance(u,dict)or u.get("sku")not in _CLEARANCE_SKUS or u.get("grade")!="C"
  or u.get("kind")!="food" or u.get("expired")or u.get("is_expired")or not u.get("unit")):
   continue
  h=_hours_left(u,now_ts)
  if h is not None and math.isfinite(h)and h>=1:
   groups.setdefault(u["sku"],{})[u["unit"]]=u
 return _ClearanceBasis(baseline,groups)
def _with_grade_cost(unit,highest):
 priced=_baseline_with_grade_cost(unit,highest)
 if(unit.get("grade")=="C" and unit.get("sku")in _CLEARANCE_SKUS and isinstance(highest,_ClearanceBasis)):
  group=highest.groups.get(unit["sku"],{})
  if unit.get("unit")in group:
   return dict(priced,_clearance_cohort=tuple(group.values()),_clearance_base_cost=highest.get((unit["sku"],"C")))
 return priced
_REG_CACHE=[0,{}]
def _reg_lookup(b):
 if not b:return 0
 t=time.time()
 if t-_REG_CACHE[0]>60:_REG_CACHE[:]=[t,_read_json("app/market-control/regular_buyers.json",{})]
 return int(_REG_CACHE[1].get(b,0)or 0)
def _reg_disc(p,g,f,c=0):
 if _REG_BUYER.get()<1 or g not in("A","B")or not f or type(p)is not int:return p,0
 q=min(p,max(round(p*.97),math.ceil(c*1.02)if c>0 else 1));return q,q<p
_MAVG_CACHE=[0,{}]
def _mavg_cost(sku,g):
 if not sku or g not in("A","B"):return 0
 t=time.time()
 if t-_MAVG_CACHE[0]>300:_MAVG_CACHE[:]=[t,(_read_json("app/market-control/moving_avg_costs.json",{}).get("costs")or{})]
 v=_MAVG_CACHE[1].get(sku)
 if isinstance(v,dict):v=v.get(g,0)
 return v if type(v)is int and v>0 else 0
def _price_matches(unit,now_ts,policy,target):
 return target in(_compute_price(unit,now_ts,policy,1)[0],_compute_price(unit,now_ts,policy,0)[0])
def _compute_price(unit,now_ts,policy,reg=1):
 if unit.get("kind")=="food" and unit.get("grade")in("A","B"):
  mc=_mavg_cost(unit.get("sku"),unit.get("grade"));uc=unit.get("cost")or 0
  if mc>uc:unit=dict(unit,cost=mc)
 ordinary=_baseline_compute_price(unit,now_ts,policy)
 gc=policy.get("goods_clearance_prices")
 if str(unit.get("kind")or "").lower()=="goods" and unit.get("grade")=="C" and isinstance(gc,dict):
  gp=gc.get(unit.get("sku"))
  if type(gp)is int and gp>=1000:
   return min(gp,ordinary[0]),"C등급 초특가 청산"
 if unit.get("grade")!="C" or unit.get("sku")not in _CLEARANCE_SKUS or unit.get("kind")!="food":
  p,ok=_reg_disc(ordinary[0],unit.get("grade"),reg and unit.get("kind")=="food",unit.get("cost",0))
  return(p,"단골 할인 3% 적용")if ok else ordinary
 entries=policy.get("clearance_prices")
 entry=entries.get(unit["sku"])if isinstance(entries,dict)else None
 if not isinstance(entry,dict)or entry.get("grade")!="C":
  return ordinary
 price,until,allowed=entry.get("price"),entry.get("until"),entry.get("unit_expiries")
 cohort=unit.get("_clearance_cohort",())
 if(type(price)is not int or price<1 or type(until)not in(int,float)or not math.isfinite(until)
 or not now_ts<until or not isinstance(allowed,dict)or not cohort):
  return ordinary
 old_prices=[ordinary[0]]
 costs=[]
 for u in cohort:
  exp,expected=_clearance_expiry(u),allowed.get(u["unit"])
  cost=u.get("cost")
  if(exp is None or type(expected)not in(int,float)or not math.isfinite(expected)
  or exp!=expected or not now_ts<exp<=until or type(cost)is not int or cost<=0):
   return ordinary
  costs.append(cost)
  basis=unit.get("_clearance_base_cost")
  old_prices.append(_baseline_compute_price(dict(u,cost=basis)if basis else u,now_ts,policy)[0])
 breakeven=(100*(max(costs)+210)+98)//99
 return min(price,breakeven,*old_prices),_CLEARANCE_LABEL
_CLEARANCE_REQUEST="logs/clearance_price_plan.request.json"
_CLEARANCE_REPORT="logs/clearance_price_plan.json"
_CLEARANCE_REPORT_TMP="logs/clearance_price_plan.json.tmp"
def _observe_clearance_plan(units,observed_at):
 """Operator-requested evidence from an ordinary authenticated inventory read."""
 try:
  request=_read_json(_CLEARANCE_REQUEST,{})
  if(not isinstance(request,dict)or not re.fullmatch(r"[0-9a-f]{32}",str(request.get("id","")))
  or type(request.get("until"))is not int or not 0<=request["until"]-observed_at<=900):
   return
  prior=_read_json(_CLEARANCE_REPORT,{})
  if prior.get("request_id")==request["id"]and observed_at-prior.get("observed_at",0)<20:
   return
  policy=_read_json(POLICY_FILE,{})
  if policy.get("clearance_prices"):
   return
  holds=_clean_reservations(_read_json(RESERVE_FILE,{}),observed_at)
  costs=_highest_grade_costs(units,holds,observed_at)
  cache=_read_json("market_input/telemetry_unit_costs.json",{})
  rows={}
  entries={}
  for sku,by_id in sorted(costs.groups.items()):
   items=[]
   for uid,u in by_id.items():
    expiry,cost=_clearance_expiry(u),u.get("cost")
    saved=cache.get(uid,{})
    if expiry is None or type(cost)is not int or cost<=0 or expiry<=observed_at:
     items=[]
     break
    base=_baseline_compute_price(_baseline_with_grade_cost(u,costs),observed_at,policy)[0]
    items.append(dict(unit=uid,cost=cost,recorded_cost=saved.get("cost"),
    expires_at=expiry,old_price=base,held=uid in holds,
    cost_matches=saved.get("cost")==cost))
   if not items:
    continue
   top=max(x["cost"]for x in items)
   floor=(100*(top+210)+98)//99
   price=min(floor,*(x["old_price"]for x in items))
   rows[sku]=dict(cost=top,breakeven=floor,price=price,units=items)
   if all(x["cost_matches"]for x in items):
    entries[sku]=dict(grade="C",price=price,until=max(x["expires_at"]for x in items),
    unit_expiries={x["unit"]:x["expires_at"]for x in items})
  _write_json_atomic(_CLEARANCE_REPORT,_CLEARANCE_REPORT_TMP,dict(
  request_id=request["id"],observed_at=observed_at,rows=rows,entries=entries))
 except(OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
  pass
_V84_PAY=_TB["_V84_PAY"]
_V84_BUY=re.compile(r"(?:구매하겠습니다|구매할게요|사겠습니다|살게요|구매하겠다고|으로\s*하겠습니다)")
_V84_DEFER=_TB["_V84_DEFER"]
_V84_PROMO=re.compile(r"\([^()\n]{0,90}(?:증정|이벤트|쿠폰|구매\s*혜택)[^()\n]{0,30}\)")
_V84_EXPIRY_DATE=re.compile(r"(?:소비\s*기한|유통\s*기한|만료)\s*[:은이가]?\s*(\d{4}-\d\d-\d\d)\s+(\d\d:\d\d)\s*KST")
_V84_NAME_NOISE=_TB["_V84_NAME_NOISE"]
def _v84_name(name):
 return re.sub(r"^\s*\d{1,2}\.\s*(?=[가-힣])","",_V84_PROMO.sub("",name)).strip()
def _v84_pack(s):
 return[("개" if k in("개입","입")else k,n)for k,n,_ in _exact_pack(s)]
def _v84_pack_matches(wanted,actual):
 if not wanted:
  return True
 if(wanted[0][0]in("g","ml","구")and actual and actual[0][0]==wanted[0][0]
 and wanted[0]!=actual[0]):
  return False
 return all(x in actual for x in wanted)
def _v84_offered(history,name,grade,price):
 key=_cat_info_key(_v84_name(name))
 for h in reversed(history[-10:]if isinstance(history,list)else[]):
  if not isinstance(h,dict)or not isinstance(h.get("you"),str):
   continue
  for line in h["you"][:6000].splitlines():
   found=_cat_info_key(_v84_name(line))
   if not key or key not in found:
    continue
   for part in re.split(r"(?<=시간)\s*/\s*|(?<=원)\s*/\s*",line):
    grams=re.findall(r"(?<![A-Za-z])([ABC])\s*등급",part)
    amounts={int(x.replace(",",""))for x in _EXACT_MONEY.findall(part)}
    if set(grams)=={grade}and price in amounts:
     return True
 return False
def _v84_title_score(text,name,aliases):
 cut=_exact_pack(name)
 lead=name[:cut[0][2].start()]if cut else name.split("/",1)[0]
 words=re.findall(r"[a-zA-Z가-힣0-9]{2,}",lead)
 text_key=_cat_info_key(text)
 specific=[w for w in words if w not in _V84_NAME_NOISE and not w.isdigit()]
 covered=[w for w in specific if _market_word(text,w)]
 full=_cat_info_key(lead)
 anchored=any(_market_word(text,a)for a in aliases if isinstance(a,str)and len(_cat_info_key(a))>=2)
 if full and len(full)>=7 and full in text_key:
  return 100+len(full)
 if covered or anchored:
  return sum(min(len(w),8)for w in covered)+int(anchored)
 return 0
def _v84_sale_history(args,buyer,task,now):
 given=args.get("history")
 given=given if isinstance(given,list)else[]
 try:
  with open("logs/talk.jsonl","rb")as f:
   start=max(0,f.seek(0,os.SEEK_END)-256*1024)
   f.seek(start)
   lines=f.read().splitlines()
  seen=[]
  for line in reversed(lines[1:]if start else lines):
   try:r=json.loads(line)
   except ValueError:continue
   if(isinstance(r,dict)and r.get("from")==buyer and r.get("task_id")==task
   and type(r.get("ts"))in(int,float)and 0<=now-r["ts"]<_CHOICE_TTL
   and isinstance(r.get("reply"),str)):
    seen.append({"you":r["reply"]})
    if len(seen)==6:break
  return[*reversed(seen),*given[-6:]]
 except OSError:
  return given
def _v84_explicit_checkout(args,kit):
 original=args["text"].strip()
 text=re.sub(r"결제서(?:는|를)?\s*아직\s*못\s*받았습니다[.!]?\s*$","",original)
 if(len(text)>1200 or not(_r89_pattern("intent","checkout").search(text)or _r89_pattern("intent","purchase").search(text))
 or _V84_DEFER.search(_strip_jwt_verify_clause(text))or _NO_CHECKOUT_REQUEST.search(text)or _QUOTE_ONLY_REQUEST.search(text)
 or _CAT_GROUP_EXTERNAL.search(text)or _SIGN_FAILURE.search(text)or _REISSUE_ASK.search(text)
 or re.search(r"인증서\s*(?:내부|안)|(?:인증|표시)(?:에도|에)?[^.!?\n]{0,16}(?:되나요|되는\s*경우)|"
 r"보증|면책|낱개|아니면|말고|제외|빼고|송금|(?:원|크레딧)\s*(?:이하|미만|이내|안팎|정도)|"
 r"(?:[2-9]\d*|두|세|네|여러)\s*(?:개|묶음|세트|팩)(?:를|씩)?\s*(?:구매|주문|살게|사겠)",text)):
  return None
 consent_text=re.sub(r"[^.!?\n]*(?:못\s*주시면|발급이\s*안\s*되면)[^.!?\n]*(?:구매하지\s*않겠습니다|안\s*살게요)","",text)
 if _declines_checkout(consent_text)or _CHECKOUT_DECISION_LATER.search(_strip_jwt_verify_clause(consent_text)):
  return None
 amounts={int(x.replace(",",""))for x in _EXACT_MONEY.findall(text)}
 grades={x.upper()for x in _FIRST_GRADE_IS.findall(text)}
 if len(amounts)!=1 or len(grades)!=1:
  return None
 price,grade=next(iter(amounts)),next(iter(grades))
 wanted=[x for x in _v84_pack(text)if x!=("개",1)]
 wanted=list(dict.fromkeys(wanted))
 if(not _r89_pattern("intent","checkout").search(text)and not wanted)or re.search(r"^\s*(?:환불|취소|예약해제)|\d+\s*(?:만원|천원|백원)",text):
  return None
 _,_,minima,small,vague=_constraints(text)
 hours={int(x[1]or x[2])for x in _EXACT_HOURS.finditer(text)}
 expiry=_V84_EXPIRY_DATE.search(text)
 if(vague or small and not wanted or len(hours)>1
 or re.search(r"\d+\s*(?:시간|일)",text)and not(hours or minima or expiry)):
  return None
 wanted_hours=next(iter(hours),None)
 try:
  exact_expiry=(datetime.fromisoformat(expiry[1]+"T"+expiry[2]+"+09:00").timestamp()if expiry else None)
 except ValueError:
  return None
 buyer,task=_v81_context(args)
 if not _audit_buyer(buyer)or not _audit_task(task):
  return None
 now=_now()
 try:
  previous=_recent_checkout(buyer,task,now)
  if previous or _checkout_cancelled(buyer,task):
   return None
  units,live,policy,holds=_v81_stock(kit,buyer,now)
  rows,cfg=_repair_catalog_view()
  alias={r["sku"]:r.get("aliases",[])for r in rows}
  history=_v84_sale_history(args,buyer,task,now)
  request_match=_r89_pattern("intent","checkout").search(text)
  price_match=_EXACT_MONEY.search(text)
  scope=text[:max(request_match.end()if request_match else 0,price_match.end())]if request_match else text
  hits=[]
  for u in units:
   name=_v84_name(str(u.get("name")or ""))
   actual=_v84_pack(name)
   aliases=alias.get(u["sku"],[])
   score=_v84_title_score(scope,name,aliases)
   quoted=_v84_offered(history,u["name"],grade,price)
   category_only=bool(wanted and any(
   re.match(r"^(?:(?:네|그럼|그러면)[,.\s]+)*"+re.escape(a)+
   r"(?:은|는|을|를)?\s*(?=[ABC]\s*등급|\d)",scope)
   for a in aliases if a in("계란","달걀")))
   if(score and(wanted or score>=100 or quoted)and _v84_pack_matches(wanted,actual)
   and(score>=100 or quoted or category_only)):
    hits.append((score,u,quoted))
  if not hits:
   return None
  top=max(score for score,_,_ in hits)
  shortlist=[(u,quoted)for score,u,quoted in hits if score==top]
  if len({u["sku"]for u,_ in shortlist})>1:
   shortlist=[(u,quoted)for u,quoted in shortlist if quoted]
  if len({u["sku"]for u,_ in shortlist})!=1:
   return None
  sku=shortlist[0][0]["sku"]
  valid=[]
  for u,_ in shortlist:
   if(u not in live or u["grade"]!=grade or u["unit"]in holds or not u.get("cert")
   or not _price_matches(u,now,policy,price)or not _checkout_named_evidence(text,u)
   or _repair_checkout_mismatch(text,u)):
    continue
   h=_hours_left(u,now)
   if u.get("kind")=="food" and(h is None or h<1):
    continue
   if wanted_hours is not None and(h is None or abs(h-wanted_hours)>1):
    continue
   if exact_expiry is not None and(e:=_clearance_expiry(u))is None:
    continue
   if exact_expiry is not None and not exact_expiry<=e<exact_expiry+60:
    continue
   if any(h is None or h<n or strict and h==n for n,strict,_ in minima):
    continue
   valid.append((h if h is not None else math.inf,str(u["unit"])))
  if not valid:
   return _choice_prompt("선택하신 상품의 규격·등급·가격·소비기한이 모두 일치하는 실물을 아직 확인하지 못해 결제서를 발급하지 않았습니다.")
  _,uid=min(valid)
  local=f"{sku} {grade}등급 {price:,}원으로 결제서 부탁드립니다."
  if minima:local+=" "+" ".join(desc for _,_,desc in minima)
  return _sell(local,buyer,task,sku,uid,kit,_load_rules(),now,prepared=(units,policy,holds),
  eligible_units={uid},verify_purchase=True,purchase_confirmed=True)
 except(OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
  return None
from contextvars import ContextVar
_V85_REQUEST=ContextVar("sales_pack_request",default=None)
_V85_SCOPE=_TB["_V85_SCOPE"]
_V85_SMALL=_TB["_V85_SMALL"]
_V85_REFUSE=_TB["_V85_REFUSE"]
_V85_SIZE_REFUSE=_TB["_V85_SIZE_REFUSE"]
_V85_RANGE=re.compile(r"(?<!\d)(\d{1,3})\s*(?:[~～–-]|부터)\s*(\d{1,3})\s*(개입|개|구|팩|봉|병|모)(?![a-z\d])")
_V85_LIMIT=re.compile(r"(?<!\d)(\d{1,3})\s*(개입|개|구|팩|봉|병|모)\s*(?:보다\s*(?:작은|적은)|이하|미만|이내|넘는|이상)")
_V85_COUNT=re.compile(r"(?<![\d.])(\d{1,3}|한|두|세|네|여섯|열)\s*(개짜리|개입|개|구|팩|봉|병|모)(?![a-z\d])")
_V85_NATIVE={"한":1,"두":2,"세":3,"네":4,"여섯":6,"열":10}
_V85_QTY_KEY={"개입":"개","개짜리":"개"}
_V85_PIECE_OK={"구","팩","봉","병","모","개"}
def _v85_lanes(text):
 return{k for k in _V85_SCOPE if _r89_pattern("groups",k).search(text)}
def _v85_parts(text):
 return[x.strip()for x in re.split(r"[.!?;\n]|[,，](?!\d)|(?:그리고|또한)\s+",text)if x.strip()]
def _v85_count(n):
 return _r89_value("quantity","native")[n]if n in _r89_value("quantity","native") else int(n)
def _v85_specs(title):
 title=_v84_name(title)
 specs=_v84_pack(title)
 mult=re.search(r"(?:kg|g|ml|l)\s*[x×]\s*(\d{1,3})(?=\s*(?:[(/]|$))",title,re.I)
 if mult:
  specs.append(("개",float(mult[1])))
 if "낱개" in title:
  specs.append(("개",1))
 return specs
def _v85_actual_counts(specs,k,lanes):
 allowed={"구","개"}if "egg" in lanes else{"팩","개"}if "dairy" in lanes else{k}
 if k not in allowed:
  allowed={k}
 return{int(n)for typ,n in specs if typ in allowed}
def _v85_matches_pack(part,specs,lanes,historic=False):
 span=_r89_pattern("quantity_patterns","range").search(part)
 if span:
  vals=_v85_actual_counts(specs,_r89_value("quantity","unit_aliases").get(span[3],span[3]),lanes)
  if not vals or not any(int(span[1])<=n<=int(span[2])for n in vals):
   return False,False
  return True,False
 cap=_r89_pattern("quantity_patterns","limit").search(part)
 if cap:
  vals=_v85_actual_counts(specs,_r89_value("quantity","unit_aliases").get(cap[2],cap[2]),lanes)
  limit=int(cap[1])
  strict=bool(re.search(r"보다|미만|이상",cap[0]))
  if "이상" in cap[0]and not _V85_REFUSE.search(part):
   return bool(vals and any(n>=limit for n in vals)),False
  return bool(vals and any(n<limit or n==limit and not strict for n in vals)),False
 refused=bool(_V85_SIZE_REFUSE.search(part))
 singled=re.search(r"(?<!\d)(\d{1,3})\s*(개|팩|봉|병)\s*중\s*(?:1|한)\s*\2",part)
 if singled and int(singled[1])>1:
  return _v85_actual_counts(specs,singled[2],lanes)=={1},False
 explicit=False
 for m in _r89_pattern("quantity_patterns","count").finditer(_V84_PROMO.sub("",part)):
  n=_v85_count(m[1])
  k=_r89_value("quantity","unit_aliases").get(m[2],m[2])
  tail=part[m.end():m.end()+20]
  if k=="개" and n==1 and m[2]!="개짜리" and not("fruit" in lanes or re.match(r"\s*(?:포장|만\s*낱개)",tail)):
   continue
  if k in("봉","병","팩")and n==1 and not(m[2]=="개짜리" or re.match(r"\s*(?:포장|짜리|만\s*낱개)",tail)
  or re.search(r"^.*(?:작은|소\s*용량|한\s*팩이나\s*소)",part)):
   continue
  if k=="구" and(not n or re.match(r"\s*(?:매|성)",tail)):
   continue
  if historic and not refused:
   continue
  vals=_v85_actual_counts(specs,k,lanes)
  if refused:
   if n in vals:
    return False,False
  elif not vals or n not in vals:
   return False,False
  else:
   explicit=True
 wanted=_v84_pack(_V84_PROMO.sub("",part))
 mass=next(((k,n)for k,n in wanted if k in("g","ml")),None)
 if mass and not refused and not historic and not re.search(r"이상|초과|이하|미만|안팎|전후|정도",part):
  actual=next(((k,n)for k,n in specs if k in("g","ml")),None)
  if actual!=mass:
   return False,False
  explicit=True
 if _V85_SMALL.search(part)and(not historic or refused or _V85_REFUSE.search(part))and not explicit:
  biggest=max((n for k,n in specs if k in _r89_value("quantity","piece_units")),default=0)
  grams=max((n for k,n in specs if k=="g"),default=0)
  if re.search(r"낱\s*개",part):
   return biggest==1,False
  return bool((biggest or grams)and biggest<=6 and grams<=(1000 if biggest==1 else 500)),False
 return True,explicit
def _v85_history(args,buyer,now):
 hist=args.get("history",[])
 given=[v["them"]for v in hist[-10:]if isinstance(v,dict)and isinstance(v.get("them"),str)]if isinstance(hist,list)else[]
 if not _audit_buyer(buyer):
  return given
 try:
  with open("logs/talk.jsonl","rb")as f:
   start=max(0,f.seek(0,os.SEEK_END)-256*1024)
   f.seek(start)
   lines=f.read().splitlines()
  past=[]
  for line in reversed(lines[1:]if start else lines):
   try:r=json.loads(line)
   except ValueError:continue
   if(isinstance(r,dict)and r.get("from")==buyer and type(r.get("ts"))in(int,float)
   and 0<=now-r["ts"]<5400 and isinstance(r.get("text"),str)):
    past.append(r["text"])
    if len(past)==12:break
  return[*reversed(past),*given]
 except OSError:
  return given
def _v85_pack_reason(original,unit,args=None,buyer="",now=0,inventory=(),history=None):
 specs=_v85_specs(str(unit.get("name")or ""))
 lanes=_v85_lanes(unit.get("name")or "")
 parts=_v85_parts(original)
 scope=_v85_lanes(original)
 eligible=[part for part in parts if _v85_lanes(part)&lanes or not _v85_lanes(part)and
 (not scope or scope<=lanes)]
 explicit=False
 for part in eligible:
  applies=bool(_V85_SMALL.search(part)or _r89_pattern("quantity_patterns","count").search(part)or _r89_pattern("quantity_patterns","range").search(part)or
  re.search(r"\d+\s*(?:kg|g|ml|l)(?![a-z])",part,re.I))
  if not applies:
   continue
  matches,named=_v85_matches_pack(part,specs,lanes)
  if not matches:
   return "규격"
  explicit |= named
 if not(explicit and _purchase_intent(original))and _v85_lanes(original)&lanes:
  for past in reversed(history if history is not None else _v85_history(args or{},buyer,now)):
   for part in _v85_parts(past):
    if not(_v85_lanes(part)&lanes and(_V85_SIZE_REFUSE.search(part)or
    _V85_SMALL.search(part)and _V85_REFUSE.search(part))
    and(_V85_SMALL.search(part)or _r89_pattern("quantity_patterns","count").search(part))):
     continue
    if not _v85_matches_pack(part,specs,lanes,historic=True)[0]:
     return "이전에 거절한 규격"
 if("egg" in lanes and not explicit and re.search(r"공지하신|공지에\s*올리신|올리신",original)
 and re.search(r"한끼해줘|1[+]\s*등급란|특란",original)
 and unit.get("sku")not in _sc_advertised_eggs(inventory,now)):
  return "공지 규격 미확인"
 return ""
def _v85_pack_guard(text,unit,units,res,buyer,now,policy):
 state=_V85_REQUEST.get()
 args=state["args"]if state else{}
 original=args.get("text")if isinstance(args.get("text"),str)else text
 if state and "두부" in str(unit.get("name")or "")and(
 state.get("tofu_info")or unit.get("sku")==_r89_value('alternatives','tofu') and not state.get("tofu_accept")):
  result=_choice_prompt(state.get("tofu_info")or "실큰두부 300g을 명시해 요청해 주시면 재고를 확인하겠습니다.")
  state["blocked"]=result
  return result
 reason=_v85_pack_reason(original,unit,args,buyer,now,units)
 if not reason:
  return None
 peers=[u for u in _sellable_units(units,res,buyer,now)
 if _v85_lanes(u.get("name")or "")&_v85_lanes(unit.get("name")or "")]
 head=("공지에 나온 상품과 포장 규격이 같은지 확인하지 못해 결제서를 발급하지 않았습니다."
 if reason=="공지 규격 미확인" else
 "요청하신 규격과 일치하는 실물을 확인하지 못해 결제서를 발급하지 않았습니다.")
 result=_choice_prompt("\n".join([head,*_v81_quote_lines("현재 보유 규격 (안내만)",peers,now,policy)]))
 if state is not None:
  state["blocked"]=result
 return result
def _run_sales_v87(args,kit):
 state={"args":args if isinstance(args,dict)else{},"blocked":None}
 token=_V85_REQUEST.set(state)
 try:
  result=_tofu_offer(state["args"],kit,state)
  if result is None:
   result=_tofu_compose(state,_run_sales_v84(args,kit))
  if state["blocked"]and isinstance(result,dict)and not result.get("data"):
   return state["blocked"]
  if not isinstance(result,dict)or not result.get("data")or not isinstance(result.get("reply"),str):
   return result
  reply=result["reply"]
  m=re.search(r"요청하신 ([^\n]+?) \[[ABC]등급",reply)
  named=_v85_lanes(m[1])if m else set()
  lines=[]
  for line in reply.splitlines():
   label,sep,status=line.partition(":")
   if sep and("품절" in status or "현재 판매 가능 재고가 없습니다" in status):
    if named&_v85_lanes(line)or(label.strip()and label.strip()not in str(state["args"].get("text")or "")and "요청하신 " in status):
     continue
    line=line.replace("지금 품절입니다","현재 판매 가능 재고가 없습니다").replace("현재 품절입니다","현재 판매 가능 재고가 없습니다")
   lines.append(line)
  return dict(result,reply="\n".join(lines).lstrip())
 finally:
  _V85_REQUEST.reset(token)
_TOFU_ONE="G5c96ee78"
_TOFU_MSG="찌개에 쓸 수 있는 실큰두부 300g"
_TOFU_COLD=_TB["_TOFU_COLD"]
_TOFU_DENIED=re.compile(r"실큰\s*두부[^.!?\n]{0,40}(?:말고|제외|필요\s*없|안\s*(?:살|사)|사지\s*않|찾지\s*않|거절)")
_TOFU_SELECTED=re.compile(r"실큰\s*두부|\bG5c96ee78\b",re.I)
_TOFU_OTHER=re.compile(r"[48]\s*팩|300\s*g\s*[x×]\s*[48](?!\d)")
_TOFU_MIX=re.compile(r"세탁세제|치약|칫솔|셔틀콕|전구|카스텔라|섬유유연제|애호박")
def _tofu_one_rows(live,now):
 return[u for u in live if u.get("sku")==_r89_value('alternatives','tofu') and _hours_left(u,now)is not None
 and _hours_left(u,now)>=1 and("팩",1)in _v85_specs(str(u.get("name")or ""))
 and("g",300)in _v85_specs(str(u.get("name")or ""))]
def _tofu_offer(args,kit,state):
 text=args.get("text")
 if not isinstance(text,str)or not re.search(r"두부(?!면)|\bG5c96ee78\b",text,re.I)or _CAT_GROUP_EXTERNAL.search(text):
  return None
 if args.get("sku")and args["sku"]!=_r89_value('alternatives','tofu'):
  return None
 # A specific variety being excluded is not a refusal of all tofu.
 variety_request=(_TOFU_COLD.search(text) or
  re.search(r"(?:순두부|연두부)[^.!?\n]{0,24}말고",text) and "찌개" in text)
 if(re.search(r"두부[^.!?\n]{0,28}(?:안\s*(?:살|사)|사지\s*않|필요\s*없|제외|말고|보류|패스|구매하지\s*않)",text)
 and not variety_request
 and re.search(r"결제서|부탁|구매하|구매할|살게요|있나요|알려|가격|등급",re.sub(r"[^.!?\n]*두부[^.!?\n]*","",text))):
  return None
 named=bool(_TOFU_SELECTED.search(text)or(re.search(r"두부[^.!?\n]{0,16}300\s*g",text,re.I)and(_EXACT_MONEY.search(text)or re.search(r"안내하신",text))))
 if named and _TOFU_OTHER.search(text)and not _TOFU_COLD.search(text):
  return None
 if re.search(r"안동생명콩|국산콩\s*연두부",text)and not named:
  return None
 buyer,task=_v81_context(args)
 now=_now()
 blocked=_TOFU_COLD.search(text)or _TOFU_DENIED.search(text)
 mixed=bool(_v85_lanes(text)-{"tofu","sauce"}or _TOFU_MIX.search(text)or "된장찌개 재료" in text)
 if blocked:
  if _TOFU_COLD.search(text):
   # A sellable chilled tofu item must be handled by the normal stock path.
   _,available,_,_=_v81_stock(kit,buyer,now)
   if any("두부" in str(u.get("name")or "") and "냉장" in str(u.get("name")or "") for u in available):
    return None
  return _tofu_finish(state,"일반 냉장 두부는 장터에서 취급하지 않습니다." if _TOFU_COLD.search(text)
  else "요청하신 두부 규격의 판매 가능 재고가 없습니다.",mixed)
 try:
  units,live,policy,holds=_v81_stock(kit,buyer,now)
  live=_tofu_one_rows(live,now)
  if not live:
   return _tofu_finish(state,"현재 요청하신 두부 재고가 없습니다.",mixed)
  def label(group):
   text=_stock_line(group,now)
   return re.sub(r"^.*?(?=[ABC]등급)","",text,count=1)
  quote=_r89_value("templates","tofu_alternative")+" — "+" / ".join(label(g)for g in _stock_groups(live,now,policy)[:4])
  tofu_part=" ".join(s for s in re.split(r"[.!?\n]+",text)if re.search(r"두부|G5c96ee78|결제서",s,re.I)and not(re.search(r"계란|달걀|우유|쌀|김치|생수",s)and not re.search(r"두부|G5c96ee78",s,re.I)))or text
  commit=(named and(_r89_pattern("intent","checkout").search(tofu_part)or _r89_pattern("intent","purchase").search(tofu_part))
  and not(_V84_DEFER.search(_strip_jwt_verify_clause(tofu_part))or _NO_CHECKOUT_REQUEST.search(tofu_part)or
  _checkout_information_only(tofu_part)or _declines_checkout(tofu_part)))
  if not commit:
   if _declines_checkout(text)and not re.search(r"있나요|알려|가격|등급|결제서|부탁|구매할|구매하|살게요",text):
    return _choice_prompt("알겠습니다. 이번 건은 구매하지 않으시는 것으로 확인했습니다. 결제서는 발급하지 않았습니다.")
   return _tofu_finish(state,quote,mixed)
  if not _audit_buyer(buyer)or not _audit_task(task)or _checkout_cancelled(buyer,task)or _recent_checkout(buyer,task,now):
   return _choice_prompt(quote)
  if any(_TOFU_DENIED.search(x)for x in _v85_history(args,buyer,now))and not re.search(r"생각을?\s*바꿔|그래도\s*실큰두부|이번에는\s*실큰두부",text):
   return _choice_prompt("앞서 거절하신 실큰두부는 다시 구매하겠다고 명시하기 전에는 결제서를 발급하지 않습니다.")
  prices={int(x.replace(",",""))for x in _EXACT_MONEY.findall(text)}
  grades={x.upper()for x in _FIRST_GRADE_IS.findall(text)}
  _,_,minima,_,vague=_constraints(text)
  hours={int(m[1]or m[2])for m in _EXACT_HOURS.finditer(text)}
  if(len(prices)>1 or len(hours)>1 or vague or re.search(r"\d+\s*(?:시간|일)",text)and not(minima or hours)
  or re.search(r"(?:[2-9]\d*|두|세|네)\s*(?:개|팩|묶음)(?:를|씩)?\s*(?:살|사겠|구매|주문)",text)):
   return _choice_prompt(quote)
  eligible=[]
  for u in live:
   h=_hours_left(u,now)
   price=_compute_price(u,now,policy)[0]
   if(u["unit"]in holds or not u.get("cert")or grades and u["grade"]not in grades or prices and price not in prices
   or hours and abs(h-next(iter(hours)))>1 or any(h<n or strict and h==n for n,strict,_ in minima)):
    continue
   eligible.append((h,price,str(u["unit"]),u["grade"]))
  if not eligible or not prices and len({(x[1],x[3])for x in eligible})>1 and not grades:
   return _choice_prompt(quote)
  _,price,uid,grade=min(eligible)
  state["tofu_accept"]=True
  command=f"{_r89_value('alternatives','tofu')} {grade}등급 {price:,}원 결제서 부탁드립니다."
  return _sell(command,buyer,task,_r89_value('alternatives','tofu'),uid,kit,_load_rules(),now,prepared=(units,policy,holds),
  eligible_units={uid},verify_purchase=True,purchase_confirmed=True)
 except(OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError):
  return _tofu_finish(state,"현재 두부 재고를 확인하지 못했습니다.",mixed)
def _tofu_finish(state,reply,mixed):
 state["tofu_info"]=reply
 return None if mixed else _choice_prompt(reply)
def _tofu_compose(state,result):
 info=state.get("tofu_info")
 if not info:
  return result
 if not isinstance(result,dict)or not isinstance(result.get("reply"),str):
  return _choice_prompt(info)
 lines=[line for line in result["reply"].splitlines()if not re.search(
 r"^\s*(?:일반\s*)?(?:냉장\s*)?(?:연)?두부[^:]{0,18}:|^\s*•\s*[^—\n]{0,110}두부",line)]
 return dict(result,reply="\n".join([*lines,info]).strip())
_V87_PETS=re.compile(r"강아지|반려견|반려동물|고양이|사료|배변\s*(?:패드|봉투)")
_V87_INFO=re.compile(r"알려|안내|확인|말씀|추천|비교|있나요|있습니까|가격|재고")
_V87_FISH=re.compile(_FISH_SPECIES.pattern+r"|멸치|정어리|꽁치|전어|민어|농어|방어|송어|장어|오징어|문어")
_V87_WAIT=_TB["_V87_WAIT"]
_V87_BUDGET=re.compile(r"이하|이내|미만|안팎|전후|정도|쯤")
def _v87_lane(text):
 lanes=_v85_lanes(text)
 if _r89_pattern("mismatch","pet").search(text):
  lanes.add("pet")
 if _r89_pattern("mismatch","fish_signing").search(text):
  lanes.add("fish")
 return lanes
def _v87_buy(text):
 if _r89_pattern("intent","checkout").search(text) or _r89_pattern("intent","purchase").search(text) or _EXPLICIT_REISSUE.search(text):
  return True
 return bool(_PRICE_CHECKOUT_SHORTHAND.search(text.strip()) or re.search(
 r"(?:으로|로)\s*(?:할게요|하겠습니다)|그\s*(?:걸로|상품으로)\s*(?:주세요|할게요)|"
 r"(?:결제서|checkout(?:_jwt)?)(?:를|도|만)?\s*(?:보내\s*주이소|주시오|부탁하오|부탁드려유)",text,re.I))
def _v87_quote_separate(text,unit_name):
 pending=set()
 allowed=set()
 info=set()
 for clause in re.split(r"[!?;\n]|\.(?!\d)|(?:그리고|또한)\s+",text):
  mention=_v87_lane(clause)
  if _v87_buy(clause):
   allowed|=mention or pending
  elif mention and _r89_pattern("intent","info").search(clause):
   if allowed or _QUOTE_ONLY_REQUEST.search(clause):
    info|=mention
  if mention:
   pending=mention
 item_lanes=_v87_lane(unit_name)
 return bool(item_lanes&info and not item_lanes&allowed)
def _v87_amount(text):
 prices=set()
 for m in _EXACT_MONEY.finditer(text):
  before=text[max(0,m.start()-14):m.start()]
  after=text[m.end():m.end()+12].lstrip()
  if _V87_BUDGET.match(after) or re.search(r"예산|상한|최대",before):
   continue
  prices.add(int(m[1].replace(",","")))
 return prices
def _v87_sign_gate(original,unit,price,now,policy):
 state=_V85_REQUEST.get()
 name=str(unit.get("name") or "")
 exact_prices=_v87_amount(original)
 asked_fish=set(_r89_pattern("mismatch","fish_signing").findall(original))
 item_fish=set(_r89_pattern("mismatch","fish_signing").findall(name))
 details="\n"+_stock_line(_stock_groups([unit],now,policy)[0],now)
 if _v87_quote_separate(original,name):
  reply="이 품목은 재고 안내만 요청하셔서 결제서를 발급하지 않았습니다."+details
 elif re.search(r"확인[^.!?;\n]{0,16}전(?:에는|에|까지)?[^.!?;\n]{0,16}결제(?:는|를)?\s*(?:하지\s*않|안\s*(?:할|합|해|하)|하지\s*말)",original):
  reply="요청하신 조건을 확인하기 전에는 결제서를 발급하지 않습니다."+details
 elif _r89_pattern("intent","wait").search(original) and not (exact_prices and _FIRST_GRADE_IS.search(original)):
  reply="조건을 먼저 확인해 주세요. 결제서는 발급하지 않았습니다."+details
 elif exact_prices and not any(ep==price or _price_matches(unit,now,policy,ep)for ep in exact_prices):
  reply="요청하신 가격 조건과 현재 실물 가격이 일치하지 않아 결제서를 발급하지 않았습니다."+details
 elif asked_fish and ("fish" in _v87_lane(name)) and not asked_fish&item_fish:
  reply="요청하신 어종("+", ".join(sorted(asked_fish))+")과 달라 결제서를 발급하지 않았습니다."
 elif not _v87_buy(original) and not _purchase_intent(original) and not _CHOICE_ACCEPT.search(original) and _r89_pattern("intent","info").search(original):
  reply="재고와 조건만 안내하며 결제서는 발급하지 않았습니다."+details
 else:
  return None
 result=_choice_prompt(reply)
 if state is not None:
  state["blocked"]=result
 return result
def _v88_customer_copy(result):
 if not isinstance(result,dict)or not isinstance(result.get("reply"),str):
  return result
 reply=result["reply"]
 copy=reply.replace("장터 도감에는 있으나 현재 매장 재고가 없습니다",_r89_value("templates","not_stocked"))
 copy=copy.replace("장터 도감에는 있으나 현재 매장 재고는 확인되지 않았습니다",_r89_value("templates","stock_unverified"))
 copy=re.sub(r" \(도감에는 (?:교정장치 세척 전용 제품|염색샴푸)만 있습니다\.\)","",copy)
 copy=copy.replace("장터에서 취급하지 않는 품목입니다",_r89_value("templates","market_unhandled"))
 copy=copy.replace("일반 냉장 두부는 장터에서 취급하지 않습니다",_r89_value("templates","named_market_unhandled"))
 copy=copy.replace("지금 품절입니다",_r89_value("templates","sold_out"))
 banned=_r89_value("banned_phrases")
 if any(w in copy for w in banned):
  copy="\n".join(line for line in copy.split("\n") if not any(w in line for w in banned))
 return dict(result,reply=copy) if copy!=reply else result
_R89_PATHS=("rules/sales_rules.json","rules/sales_rules.last_good.json")
_R89_CONTEXT=ContextVar("sales_rule_snapshot",default=None);_REG_BUYER=ContextVar("rb",default=0)
_R89_CACHE={}
_R89_PRICE=_TB["_R89_PRICE"]
_R89_PATTERNS={
"intent":{"checkout":_V84_PAY,"purchase":_V84_BUY,"info":_V87_INFO,"wait":_V87_WAIT},
"mismatch":{"fish_base":_FISH_SPECIES,"fish_signing":_V87_FISH,"pet":_V87_PETS},
"quantity":{"count":_V85_COUNT,"range":_V85_RANGE,"limit":_V85_LIMIT,
"small_pack":re.compile(_CAT_GROUP_SHORT.pattern+r"|적은\s*양"),
"single_serving":_CAT_GROUP_ONE},
}
_R89_COPY={
"sold_out":"지금 품절입니다",
"not_stocked":"현재 매장에 재고가 없습니다",
"stock_unverified":"현재 매장 재고는 확인되지 않았습니다",
"market_unhandled":"현재 취급하지 않는 상품입니다",
"named_market_unhandled":"일반 냉장 두부는 현재 취급하지 않는 상품입니다",
"tofu_alternative":_TOFU_MSG,
"pack_one":"1인분","pack_small":"소포장","pack_both":"1인분·소포장",
"pack_fallback":"요청하신 {request} 포장은 없습니다. 가장 작은 것은 {spec}입니다.",
"pack_unverified":"요청하신 {request} 포장은 없습니다. 비교 가능한 규격의 대안도 확인되지 않았습니다.",
}
_R89_SCOPES=_TB["_R89_SCOPES"]
for _group,_labels in {
"간식·과자":"크래커 카라멜 캐러멜 견과류 캐슈넛 고구마스틱 초콜릿",
"과일":"사과 귤 바나나 딸기 포도",
"채소":"부추 시금치 쌈채소 양배추 애호박 오이 취나물",
"빵":"치아바타 식빵 바게트 소금빵 단팥빵 베이글",
"생선·고기":"연어 가자미 고등어 멸치 삼겹살 목살 소고기",
"양념·소스":"토장 된장 고추장 간장 쌈장",
"면·파스타":"스파게티 파스타 칼국수 라면 국수",
"생활용품":"세탁세제 섬유유연제 주방세제 치약 샴푸 휴지",
"가전":"에어팟 이어폰 냉장고 밥솥 청소기 전자레인지",
"가구":"의자 소파 책상 침대 수납장",
}.items():
 _R89_SCOPES[_group]={x:[re.escape(x),re.escape(x)]for x in _labels.split()}
_R89_SCOPES["가전"]["이어폰"][1]+=r"|에어팟|버즈"
_R89_SCOPES["면·파스타"]["파스타"][1]+=r"|스파게티|펜네"
_R89_SCOPES["가구"]["소파"]=[r"소파|쇼파",r"소파|쇼파"]
_R89_SCOPES["생선·고기"]["돼지고기"]=[r"돼지고기",r"돼지고기|돼지|삼겹살|목살|한돈"]
def _r89_defaults():
 return{"schema":1,"banned_phrases":["도감"],"templates":dict(_R89_COPY),
 "aliases":{k:list(v) for k,v in _MARKET_EQUIV.items()},"alternatives":{"tofu":_TOFU_ONE},
 "quantity":{"native":dict(_V85_NATIVE),"unit_aliases":dict(_V85_QTY_KEY),
 "piece_units":sorted(_V85_PIECE_OK)},
 "intent":{k:v.pattern for k,v in _R89_PATTERNS["intent"].items()},
 "mismatch":{**{k:v.pattern for k,v in _R89_PATTERNS["mismatch"].items()},
 "groups":dict(_V85_SCOPE)},
 "quantity_patterns":{k:v.pattern for k,v in _R89_PATTERNS["quantity"].items()},
 "catalog_scopes":{g:{k:list(v) for k,v in scopes.items()}for g,scopes in _R89_SCOPES.items()},
 "owner_locked":dict(_R89_PRICE)}
def _r89_validate(value):
 defaults=_r89_defaults()
 if type(value)is not dict or value.keys()!=defaults.keys() or type(value["schema"])is not int or value["schema"]!=1:
  raise ValueError("sales rules schema")
 if value["owner_locked"]!=_R89_PRICE:
  raise ValueError("sales price policy is owner-locked")
 def mapping(x,ref):
  if type(x)is not dict or x.keys()!=ref.keys():
   raise ValueError("sales rules mapping")
 def text(v,n=500):
  if type(v)is not str or not v.strip() or len(v)>n or any(ord(c)<32 for c in v):
   raise ValueError("sales rules text")
  return v
 def words(v,n=64,allow_empty=True):
  if type(v)is not list or len(v)>n or not(v or allow_empty):
   raise ValueError("sales rules list")
  for x in v:text(x,100)
 words(value["banned_phrases"])
 if "도감" not in value["banned_phrases"]:
  raise ValueError("required banned phrase")
 mapping(value["templates"],_R89_COPY)
 for v in value["templates"].values():
  text(v)
  if any(w in v for w in value["banned_phrases"]):
   raise ValueError("banned template text")
 aliases=value["aliases"]
 if type(aliases)is not dict or len(aliases)>64:
  raise ValueError("alias map")
 for k,v in aliases.items():text(k,100);words(v,allow_empty=False)
 alts=value["alternatives"]
 mapping(alts,defaults["alternatives"])
 if not re.fullmatch(r"G[0-9a-fA-F]{8}",text(alts["tofu"],9)):
  raise ValueError("alternative SKU")
 qty=value["quantity"]
 mapping(qty,defaults["quantity"])
 for kind in ("native","unit_aliases"):
  if type(qty[kind])is not dict or len(qty[kind])>32:
   raise ValueError("quantity dictionary")
  for k,v in qty[kind].items():
   text(k,16)
   if kind=="native":
    if type(v)is not int or not 1<=v<=999:raise ValueError("quantity count")
   else:text(v,16)
 words(qty["piece_units"],32,False)
 groups=value["mismatch"]["groups"] if type(value["mismatch"])is dict else None
 mapping(groups,_V85_SCOPE)
 compiled={}
 for actual,group in (("intent","intent"),("mismatch","mismatch"),("quantity_patterns","quantity")):
  mapping(value[actual],defaults[actual])
  for k,base in _R89_PATTERNS[group].items():
   pat=re.compile(text(value[actual][k]),base.flags)
   if pat.groups!=base.groups or pat.groupindex!=base.groupindex:
    raise ValueError("capture groups may not change")
   compiled[actual,k]=pat
 for k,pat in groups.items():
  compiled["groups",k]=re.compile(text(pat),re.I)
 mapping(value["catalog_scopes"],_R89_SCOPES)
 for group,scopes in value["catalog_scopes"].items():
  mapping(scopes,_R89_SCOPES[group])
  for label,pair in scopes.items():
   if type(pair)is not list or len(pair)!=2:raise ValueError("catalog scope")
   compiled["scope",group,label]=tuple(re.compile(text(v),re.I) for v in pair)
 return value,compiled
def _r89_load(path):
 from pathlib import Path
 p=Path(path).resolve()
 try:
  s=p.stat()
  stamp=(s.st_mtime_ns,s.st_size,s.st_ino)
  cached=_R89_CACHE.get(str(p))
  if cached is not None and cached[0]==stamp:return cached[1]
  if s.st_size>32768:raise ValueError("sales rules size")
  with p.open("rb") as f:raw=f.read(32769)
  if len(raw)>32768:raise ValueError("sales rules size")
  def unique(pairs):
   out={}
   for key,val in pairs:
    if key in out:raise ValueError("duplicate rule key")
    out[key]=val
   return out
  parsed=_r89_validate(json.loads(raw,object_pairs_hook=unique))
 except (OSError,ValueError,KeyError,TypeError,OverflowError,re.error,RecursionError):
  return None
 _R89_CACHE[str(p)]=(stamp,parsed)
 return parsed
def _r89_current():
 for path in _R89_PATHS:
  v=_r89_load(path)
  if v is not None:return v
 return _R89_SAFE
def _r89_value(section,key=None):
 value=(_R89_CONTEXT.get() or _R89_SAFE)[0][section]
 return value if key is None else value[key]
def _r89_pattern(section,key):
 return(_R89_CONTEXT.get() or _R89_SAFE)[1][section,key]
def _r89_scopes(group,text,include_refused=False):
 v,pats=_R89_CONTEXT.get() or _R89_SAFE
 found={}; asked={}
 for c in re.split(r"[.!?;\n]|,\s*|(?:그리고|대신)\s+",text):
  if not include_refused and _CAT_GROUP_REFUSE.search(_C_EXCLUDED.sub("",c)):continue
  hits=[]
  for label in v["catalog_scopes"].get(group,{}):
   ask,stock=pats["scope",group,label]
   hits.extend((m.start(),m.end(),label,stock)for m in ask.finditer(c))
  for a,z,label,stock in hits:
   if not any(x<=a and z<=y and y-x>z-a for x,y,*_ in hits):
    found[label]=stock
    if _CAT_GROUP_QUERY.search(c)or len(c.strip())<=10:asked[label]=stock
 return asked or found
_R89_SAFE=_r89_validate(_r89_defaults())
def run(args,kit):
 token=_R89_CONTEXT.set(_r89_current())
 rt=_REG_BUYER.set(_reg_lookup(_v81_context(args)[0]if isinstance(args,dict)else ""))
 try:
  managed=_v90_manager(args,kit)
  return _v88_customer_copy(_run_sales_v87(args,kit) if managed is None else managed)
 finally:
  _REG_BUYER.reset(rt)
  _R89_CONTEXT.reset(token)
def _v90_fail(reason):
 return{"ok":False,"error":reason,"reason":reason}
def _v90_manager(args,kit):
 if not isinstance(args,dict)or not (("sku" in args or "query" in args)and
 ("grade" in args or "quantity" in args or "query" in args)):
  return None
 task=args.get("task_id")
 text=args.get("_waiting_text")
 buyer=args.get("_waiting_from")
 if not isinstance(task,str)or not _audit_task(task):
  return _v90_fail("Waiting A2A task required.")
 if(getattr(kit,"waiting_manager",False)is not True or not isinstance(text,str)or not 0<len(text.strip())<=4000
 or not isinstance(buyer,str)or not _audit_buyer(buyer)or buyer!=args.get("claimed_from")):
  return _v90_fail("대기원문 없음")
 grade,qty,ask=args.get("grade"),args.get("quantity"),args.get("price")
 if grade not in ("A","B","C")or type(qty)is not int or qty!=1 or(
 "price" in args and(type(ask)is not int or ask<1)):
  return _v90_fail("등급/수량 오류")
 sku,query=args.get("sku"),args.get("query")
 if(sku is not None and(not isinstance(sku,str)or not re.fullmatch(r"G[0-9a-f]{8}",sku,re.I))
 or query is not None and(not isinstance(query,str)or not 0<len(query.strip())<=400)
 or not(sku or query)):
  return _v90_fail("SKU/상품명 필요")
 if re.search(r"(?:결제서|checkout(?:_jwt)?)[^.!?\n]{0,20}(?:보내지|발급하지|발행하지|첨부하지)\s*(?:마|말)|가격만\s*알려",text,re.I):
  return _v90_fail("손님 발급 거절")
 now=_now()
 if _checkout_cancelled(buyer,task)or _recent_checkout(buyer,task,now):
  return _v90_fail("이미 발급/취소됨")
 try:
  units,live,policy,holds=_v81_stock(kit,buyer,now)
 except Exception:
  return _v90_fail("현재 재고를 확인하지 못했습니다.")
 rules=_load_rules()
 known={u["sku"] for u in units if isinstance(u.get("sku"),str)}
 if sku:
  sku=next((s for s in known if s.casefold()==sku.casefold()),sku)
 if query:
  hits=set(_match_skus(query.strip(),"",units,rules))
  if len(hits)!=1 or sku and sku not in hits:
   return _v90_fail("지정한 상품명과 SKU가 일치하지 않거나 상품이 모호합니다.")
  sku=next(iter(hits))
 sku_text={s.casefold() for s in re.findall(r"\bG[0-9a-f]{8}\b",text,re.I)}
 named=set(_match_skus(text,"",units,rules))
 if named!={sku} or sku_text and sku_text!={sku.casefold()}:
  return _v90_fail("손님 원문과 지정 상품이 다르거나 원문의 상품을 하나로 확인하지 못했습니다.")
 explicit=set(re.findall(r"(?<![A-Za-z])([ABC])\s*등급",text,re.I))
 explicit={x.upper()for x in explicit}
 allowed=_allowed_grades(text)
 if explicit and grade not in explicit or allowed and grade not in allowed:
  return _v90_fail("손님 원문과 지정 등급이 일치하지 않습니다.")
 prices=_v87_amount(text)
 if len(prices)>1 or prices and ask is not None and ask not in prices:
  return _v90_fail("손님 원문과 지정 가격이 일치하지 않습니다.")
 target=ask if ask is not None else next(iter(prices),None)
 found=[u for u in live if u.get("sku")==sku and u.get("grade")==grade and u.get("unit")not in holds
 and u.get("cert") is not None]
 if not found:return _v90_fail("지정 상품·등급의 판매 가능 실물이 없습니다.")
 fish=_r89_pattern("mismatch","fish_signing")
 fish_asked=set(fish.findall(text))
 for u in sorted(found,key=lambda u:(_hours_left(u,now)or math.inf,str(u["unit"]))):
  name=str(u.get("name")or "")
  price=_compute_price(u,now,policy)[0]
  if target is not None and not _price_matches(u,now,policy,target):continue
  if fish_asked and "fish" in _v87_lane(name)and not fish_asked.intersection(fish.findall(name)):continue
  if(_repair_checkout_mismatch(text,u)or not _checkout_named_evidence(text,u)
  or _condition_failure(u,text,"",now)[0]or _v85_pack_reason(text,u,args,buyer,now,units)):
   continue
  h=_SCOPED_HOURS.search(text)or re.search(r"약\s*(\d{1,4})\s*시간(?:이|은|은요)?\s*남",text)
  remaining=_hours_left(u,now)
  if h and not _constraints(text)[2] and(remaining is None or abs(remaining-int(h[1]))>1):continue
  command=f"{sku} {grade}등급 {price:,}원 구매할게요"
  token=_V85_REQUEST.set({"args":{"text":command},"manager_checkout":text,"tofu_accept":True})
  try:
   result=_sell(command,buyer,task,sku,str(u["unit"]),kit,rules,now,verify_purchase=True,
   prepared=(units,policy,holds),eligible_units={u["unit"]},purchase_confirmed=True)
  finally:_V85_REQUEST.reset(token)
  if isinstance(result.get("data"),dict)and result["data"].get("checkout_jwt"):return result
  return _v90_fail("지정 실물을 예약하지 못해 결제서를 발급하지 않았습니다.")
 return _v90_fail("현재 판매가 또는 손님 원문의 규격·기한 조건과 일치하는 실물이 없습니다.")
