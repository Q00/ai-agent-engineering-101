import json

def run(args, kit):
    try:
        with open('card.json',encoding='utf-8') as f: card=json.load(f)
    except Exception: card={}
    item={k:args[k] for k in ['sku','name','unit','grade','price','quantity','purchase_method']}
    key='products' if isinstance(card.get('products'),list) else 'catalog'
    arr=card.get(key,[]) if isinstance(card.get(key,[]),list) else []
    arr=[x for x in arr if isinstance(x,dict) and x.get('sku')!='T']
    found=False
    for i,x in enumerate(arr):
        if x.get('unit')==item['unit'] or (x.get('sku')==item['sku'] and x.get('grade')==item['grade']): arr[i]=item; found=True; break
    if not found: arr.append(item)
    card[key]=arr
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
    return {'ok':True,'key':key,'count':len(arr),'products':arr}
