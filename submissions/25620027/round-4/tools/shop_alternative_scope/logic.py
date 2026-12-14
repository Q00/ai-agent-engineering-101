import fcntl
import hashlib
import json
import re
import runpy
from pathlib import Path


DECLINE = re.compile(r'안\s*(?:사(?:[요겠는니]|(?=[.!?\s]|$))|산다|살게|살래|삽니다)|사지\s*않|구매\s*(?:안|하지\s*않)|필요\s*없|제외해|말고')
CONDITION = re.compile(r'(?:않으면|안\s*되면|비싸면|없으면|할\s*경우)')
PRONOUN = re.compile(r'^(?:그건|그\s*거|그\s*품목|그\s*상품|그\s*대안|그\s*추천|추천하신)')
CODE = re.compile(r'(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])',re.I)
TASK_FIELD = 'checkout-alternative-scope.json'
def read(path, default):
    try: return json.loads(path.read_bytes())
    except (OSError,ValueError): return default


def catalog(root):
    items=read(root/'catalog_index.json',{}).get('items') or {}
    return {k:{**r,'sku':k} for k,r in items.items() if isinstance(r,dict)}


def history_text(value):
    if isinstance(value,str):return value
    if isinstance(value,dict):
        return ' '.join(history_text(value[field]) for field in ('text','parts','content') if field in value)
    if isinstance(value,list):return ' '.join(map(history_text,value))
    return ''


def ticket_skus(value):
    if isinstance(value,dict):
        if value.get('checkout_jwt') and isinstance(value.get('sku'),str):yield value['sku']
        for field,part in value.items():
            if field!='checkout_jwt' and isinstance(part,(dict,list)):yield from ticket_skus(part)
    elif isinstance(value,list):
        for part in value:yield from ticket_skus(part)


def rejected(text,history,items,matcher,choose):
    blocked=set()
    previous=set()
    for event in [*(history or ()),{'other':text}]:
        if not isinstance(event,dict):continue
        if 'you' in event:
            previous=set(ticket_skus(event.get('data') or event['you']))
            if not previous:
                shown=history_text(event['you'])
                previous={s for s in CODE.findall(shown) if s in items}
            continue
        message=history_text(next((event[k] for k in ('other','user','customer') if k in event),''))
        for part in re.split(r'[.!?。\n,]',message):
            if not (denial:=DECLINE.search(part)) or CONDITION.search(part[:denial.start()]):continue
            subject=part[:denial.start()].strip()
            if PRONOUN.search(subject) or not subject:
                if len(previous)==1:blocked.update(previous)
                continue
            named={sku for sku in CODE.findall(subject) if sku in items}
            if not named:
                _,_,groups=choose(subject,list(items.values()),matcher,items.values())
                named={sku for group in groups.values() for sku in group}
            if not named:
                stem=re.sub(r'(?:은|는|을|를|이|가|도)\s*$','',subject.strip()).split()
                if stem and 1<len(term:=stem[-1])<=18:
                    named={sku for sku,row in items.items() if term in str(row.get('name') or '')}
            if previous&named:named&=previous
            blocked.update(named)
    return blocked


def requested_missing(*args):
    source=runpy.run_path('tools/shop_item_presence/logic.py')
    return source['requested_missing'](*args)


def authorized(root,task,text,offers,now):
    entries=read(root/TASK_FIELD,{})
    fingerprint=hashlib.sha256(text.strip().encode()).hexdigest()
    return {v['digest'] for v in offers if isinstance(v,dict)
            and (r:=entries.get(v.get('digest'))) and r.get('task')==task
            and r.get('question')==fingerprint and now-100<=r.get('at',0)<=now+2
            and r.get('sku')==v.get('sku') and r.get('unit')==v.get('unit') and r.get('grade')==v.get('grade')}


def grant(root,task,text,data,rows,now):
    by_id={row['unit']:row for row in rows}
    entries={k:r for k,r in read(root/TASK_FIELD,{}).items() if now-100<=r.get('at',0)<=now+2}
    fingerprint=hashlib.sha256(text.strip().encode()).hexdigest()
    result=[]
    for ticket in data.get('checkout_jwts') or []:
        token=ticket.get('checkout_jwt')
        u=by_id.get(ticket.get('unit'))
        if not isinstance(token,str) or u is None or u['sku']!=ticket.get('sku'):continue
        d=hashlib.sha256(token.encode()).hexdigest()
        entries[d]={'task':task,'question':fingerprint,'unit':u['unit'],'sku':u['sku'],'grade':u['grade'],'at':now}
        result.append({'ts':now,'digest':d,'sku':u['sku'],'grade':u['grade']})
    if result:
        path=root/TASK_FIELD
        stage=path.with_suffix('.tmp')
        stage.write_text(json.dumps(entries,ensure_ascii=False)+'\n')
        stage.replace(path)
        with (root/'checkout-alternative-events.jsonl').open('a') as out:
            for row in result:out.write(json.dumps(row,ensure_ascii=False)+'\n')


DECLINE_FIELD='checkout-alternative-declines.json'


def task_exclusions(root,task,now):
    if not isinstance(task,str) or not task:return set()
    entry=read(root/DECLINE_FIELD,{}).get(task) or {}
    return set(entry.get('skus') or []) if now-86400<=entry.get('at',0)<=now+2 else set()


def capture_declines(root,task,text,history,now,items,matcher,choose):
    current=task_exclusions(root,task,now)
    if not (DECLINE.search(text) or any(DECLINE.search(history_text(event.get('other') or event.get('user')))
                for event in history if isinstance(event,dict))):return current
    discovered=rejected(text,history,items,matcher,choose)
    if not discovered-current:return current
    with (root/'checkout-reservations.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        data={k:v for k,v in read(root/DECLINE_FIELD,{}).items() if now-86400<=v.get('at',0)<=now+2}
        merged=current|set(data.get(task,{}).get('skus',[]))|discovered
        data[task]={'at':int(now),'skus':sorted(merged)}
        target=root/DECLINE_FIELD
        draft=target.with_suffix('.tmp')
        draft.write_text(json.dumps(data,ensure_ascii=False)+'\n')
        draft.replace(target)
        return merged


def clear_rejected(result,blocked,items):
    if not isinstance(result,dict) or not blocked:return result
    names={label for sku in blocked for row in (items.get(sku,{}),)
           for label in (row.get('name'),str(row.get('category') or '').split('>')[-1].strip())
           if isinstance(label,str) and len(label)>1 and label not in ('식품','채소','비식품','과일','반찬','나물')}
    skip=lambda line:bool(blocked.intersection(CODE.findall(line))) or any(label in line for label in names)
    data=dict(result.get('data') or {})
    offered=data.get('checkout_jwts') or []
    kept=[item for item in offered if item.get('sku') not in blocked]
    if len(kept)!=len(offered):
        data['checkout_jwts']=kept
        data.pop('checkout_jwt',None)
        data.pop('quote',None)
    elif (data.get('quote') or {}).get('sku') in blocked:
        data.pop('checkout_jwt',None)
        data.pop('quote',None)
    lines=[line for line in str(result.get('reply') or '').splitlines() if not skip(line)]
    if not kept and not data.get('checkout_jwt') and not lines:
        return {'reply':'말씀하신 대안은 빼겠습니다. 찾으시는 다른 품목이 있나요?','state':'input_required'}
    return {**result,'reply':'\n'.join(lines),'data':data}



def run(args,kit):
    return {'mode':'same-dialogue refusal and exact checkout admission'}
