import json,re,runpy

GRADE=re.compile(r'(?<![A-Za-z])([ABC])\s*등급',re.I)
def load(name):return runpy.run_path('tools/'+name+'/logic.py')

PACK_QUESTION=re.compile(r'몇\s*(?:그램|킬로|g\b|kg\b|팩|개|인분)|중량|내용량|포장\s*(?:양|크기|용량)|용량|한\s*팩.{0,14}양',re.I)
STORAGE_QUESTION=re.compile(r'보관\s*(?:상태|방법|조건|온도)|(?:어떻게|어디에)\s*보관|냉장인가|냉동인가|상온인가')
GRADE_QUESTION=re.compile(r'등급.{0,18}(?:뭐|무엇|확인|알려|어떻|표시|빠졌)|(?:무슨|어떤|실제)\s*등급')
FACT_TURN=re.compile(r'환불|결제\s*(?:거절|실패|취소)|교환|반품|새\s*결제서|구매\s*취소|서명|새\s*상품')
CLOSED_TURN=re.compile(r'사지\s*않|안\s*(?:사겠|살게|삽니다)|구매\s*(?:하지\s*않|안\s*할|취소)|됐습니다|그만|주문\s*취소|이번엔\s*패스')
PURCHASE_TURN=re.compile(r'결제서|체크아웃|checkout|구매할게|살게|사겠습니다',re.I)
SKU_LITERAL=re.compile(r'(?<![a-z0-9])G[0-9a-f]{8}(?![a-z0-9])',re.I)
PACK_AMOUNT=re.compile(r'(?<![\d.])\d+(?:\.\d+)?\s*(?:kg|mg|g|ml|l)(?![a-z])|\d+\s*(?:구|인분|개|팩|봉|병)(?![가-힣])',re.I)


def product_followup(text,task,prior_rows,table,new_product):
    pack,storage,grade=(p.search(text) for p in (PACK_QUESTION,STORAGE_QUESTION,GRADE_QUESTION))
    if not task or not (pack or storage or grade) or FACT_TURN.search(text) or CLOSED_TURN.search(text) or PURCHASE_TURN.search(text):
        return None
    last=next((r for r in reversed(prior_rows) if r.get('task')==task and r.get('reply')),None)
    if not last or last.get('status') in ('missing','unavailable','reserved') or CLOSED_TURN.search(str(last.get('text') or '')):
        return None
    offered=last.get('quoted_skus') or ()
    if not offered:
        offered=[sku for sku in (last.get('named_skus') or ()) if table.get(sku,{}).get('name')
                 and table[sku]['name'] in last['reply']]
    if not offered and ' 말씀하시는군요. ' in last['reply']:
        name=last['reply'].split(' 말씀하시는군요. ',1)[0]
        offered=[sku for sku,row in table.items() if row.get('name')==name]
    if len(set(offered))!=1:
        return None
    key=offered[0]
    if key not in table or any(m[0].casefold()!=key.casefold() for m in SKU_LITERAL.finditer(text)):
        return None
    product=table[key]
    name=product.get('name')
    if not isinstance(name,str) or not name or new_product(text,key):
        return None
    facts=[]
    if pack:
        amounts=list(dict.fromkeys(PACK_AMOUNT.findall(name)))
        facts.append(f'상품 표기에 적힌 포장량은 {amounts[0]}입니다.' if len(amounts)==1 else
                     '한 팩 중량이 상품 정보에 표시되어 있지 않아 확인할 수 없어요.')
    if storage:
        facts.append('실제 보관 상태는 제공된 상품 정보에서 확인할 수 없어요.')
    if grade:
        seen={m[1].upper() for m in GRADE.finditer(last['reply'])}
        facts.append(f'직전에 안내한 등급은 {next(iter(seen))}등급입니다.' if len(seen)==1 else
                     '직전에 안내한 등급은 확인할 수 없어요.')
    return {'reply':name+' 말씀하시는군요. '+' '.join(facts),'state':'input_required'}


def followup_route(args,now,root):
    request=str(args.get('text') or '')
    if not any(p.search(request) for p in (PACK_QUESTION,STORAGE_QUESTION,GRADE_QUESTION)):
        return None
    task=args.get('task_id')
    table=json.loads((root/'catalog_index.json').read_bytes())['items']
    match=load('shop_match')
    scoped=load('shop_query_scope')
    prior=load('shop_checkout_intent_filter')['task_rows'](root,task,now)
    def other(text,key):
        for question in (PACK_QUESTION,STORAGE_QUESTION,GRADE_QUESTION):
            text=question.sub(' ',text)
        lowered=text.casefold()
        names={}
        for sku,row in table.items():
            name=str(row.get('name') or '').casefold()
            for token in match['WORD'].findall(name):
                if token in lowered:
                    names.setdefault(token,set()).add(sku)
        if any(names[token]-{key} and key not in names[token]
               for _,_,token in match['name_hits'](text,names)):
            return True
        category=table[key]
        for item in match['analyze'](text).get('items',()):
            label=item.get('label')
            if label in scoped['CAT'] and not scoped['category_matches'](category,label):
                return True
            if label and re.search(re.escape(str(label)),text) and not match['matches'](category,item):
                return True
        return False
    return product_followup(request,task,prior,table,other)



def run(args,kit):return {'mode':'same-task product facts without checkout'}
