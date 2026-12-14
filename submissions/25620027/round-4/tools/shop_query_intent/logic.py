import re,runpy
SKU=re.compile(r"\bG[0-9a-f]{8}\b",re.I)
REFUSE=re.compile(r"(?:은|는|을|를|이|가)?\s*(?:말고|제외|안\s*(?:사|산|살)|사지\s*않|필요\s*없)")
DRIED=re.compile(r"멸치|건어물|육수|어포|젓갈|건조")
NEAR=re.compile(r"임박|기한.{0,8}짧|당일")
NO_C=re.compile(r"\bC\s*등급",re.I)
CONSENT=re.compile(r"괜찮|좋아요|가능해|받을게|살게|상관없|원해")


def compact(text):
    return re.sub(r'[^가-힣a-z0-9]', '', str(text or '').casefold())

def catalog(reader, root):
    data = reader['read'](root/'catalog_index.json', {}).get('items') or {}
    if isinstance(data, list):
        return {x['sku']: x for x in data if isinstance(x, dict) and x.get('sku')}
    return {k: {**v, 'sku': k} for k, v in data.items() if isinstance(v, dict)}

def literal(text, values):
    whole = compact(text)
    return [v for v in (values or []) if isinstance(v, str) and 2 <= len(v) <= 60 and compact(v) in whole]

def refused_labels(phrases):
    return [compact(REFUSE.split(v,1)[0].split()[-1]) for v in phrases
            if REFUSE.search(v) and REFUSE.split(v,1)[0].split()]

def candidates(scope, table, item, category, text, rejected):
    direct = {m[0].casefold() for m in SKU.finditer(text) if not REFUSE.match(text[m.end():])}
    key = compact(item)
    matches = set()
    for sku, row in table.items():
        name = compact(row.get('name'))
        category_match = scope['category_matches'](row, category)
        if any(sku.casefold() in v.casefold() for v in rejected) or any(v and v in name for v in refused_labels(rejected)):
            continue
        if category == '생선' and DRIED.search(str(row.get('name', ''))) and not DRIED.search(item):
            continue
        words=[compact(v) for v in item.split() if len(compact(v))>=2]
        named=bool(key and (key in name or key==compact(sku) or len(words)>1 and all(v in name for v in words)))
        if category_match or named and (category == '기타' or key == compact(sku)):
            matches.add((sku, named, sku.casefold() in direct))
    exact = {sku for sku, named, _ in matches if named}
    codes = {sku for sku, _, coded in matches if coded}
    generic = key == compact(category) or key in {'물','달걀','야채','채소','제철나물','신선한채소','신선한생선','생선반찬'}
    return codes or ({sku for sku, _, _ in matches} if generic else exact)

def plans(rows, text, table, scope):
    labels = runpy.run_path('tools/shop_item_presence/logic.py').get('valid_label',lambda value:True)
    result = []
    for entry in rows:
        if not isinstance(entry, dict):
            continue
        item, category = entry.get('item'), entry.get('category')
        if not labels(item) or not compact(item) or compact(item) not in compact(text):
            continue
        accepts = literal(text, entry.get('accepts'))
        rejects = literal(text, entry.get('rejects'))
        occurrences=list(re.finditer(re.escape(item),text,re.I))
        if occurrences and all(REFUSE.match(text[v.end():]) for v in occurrences):
            continue
        if any(compact(item) in compact(s) and REFUSE.search(s) for s in rejects):
            continue
        accepted_alts = [c for c in entry.get('alternative_categories', [])
                         if c in scope['FOOD'] and category in scope['FOOD']
                         and any(re.search(scope['CAT'][c], phrase, re.I) and CONSENT.search(phrase) and not REFUSE.search(phrase) for phrase in accepts)
                         and not any(compact(c) in compact(x) for x in rejects)]
        grade = entry.get('grade')
        if grade not in ('A','B','C','AB'):
            grade = None
        reject_c = any(NO_C.search(v) for v in rejects)
        if reject_c:
            if grade == 'C':
                continue
            grade = grade or 'AB'
        hours = entry.get('life_hours')
        # A numeric hour floor must be evidenced; the model cannot invent a date boundary.
        mentioned = set(re.findall(r'(?<!\d)(\d{1,3})\s*시간', text))
        hours = hours if type(hours) is int and str(hours) in mentioned and 1 <= hours <= 720 else None
        if any(NEAR.search(v) for v in accepts) and not mentioned:
            hours = None
        if any(NEAR.search(v) for v in rejects):
            hours = max(hours or 0, 6)
        quantity = entry.get('quantity')
        quantity = quantity if type(quantity) is int and 1 <= quantity <= 20 else 1
        result.append({'item':item, 'category':category, 'matching':candidates(scope,table,item,category,text,rejects),
                       'grade':grade, 'quantity':quantity, 'pack':entry.get('pack'),'accepts':accepts,
                       'life_hours':hours, 'accepted_alts':accepted_alts,'rejects':rejects,
                       'use':entry.get('use'),'catalog_category':bool(any(scope['category_matches'](r, category) for r in table.values()))})
    return result

def order_text(plan):
    terms=[plan['item'],'결제서',f"{plan['quantity']}개"]
    if plan.get('pack')=='small':
        terms.append('소포장')
    if plan.get('grade'):
        terms.append(('A·B' if plan['grade']=='AB' else plan['grade'])+'등급만')
    if plan.get('life_hours'):
        terms.append(f"남은 기한 {plan['life_hours']}시간 이상")
    return ' '.join(terms)

def run(args,kit):
    return {'purpose':'model evidence and exact catalog candidates'}
