import json, os

def run(args, kit):
    path='card.json'
    try:
        with open(path, encoding='utf-8') as f: card=json.load(f)
    except Exception:
        card={}
    item={k:args[k] for k in ['sku','name','unit','grade','price','quantity','purchase_method']}
    key='products' if isinstance(card.get('products'),list) else ('catalog' if isinstance(card.get('catalog'),list) else 'products')
    arr=card.get(key,[])
    if not isinstance(arr,list): arr=[]
    replaced=False
    for i,x in enumerate(arr):
        if isinstance(x,dict) and (x.get('sku')==item['sku'] or (x.get('unit')==item['unit'] and x.get('name')==item['name'])):
            arr[i]=item; replaced=True; break
    if not replaced: arr.append(item)
    card[key]=arr
    with open(path,'w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
    return {'ok':True,'key':key,'count':len(arr),'products':arr}
