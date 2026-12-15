import json, os

def run(args, kit):
    path='card.json'
    obj={}
    if os.path.exists(path):
        try:
            with open(path,encoding='utf-8') as f: obj=json.load(f)
        except Exception: obj={}
    item={k:args[k] for k in ('sku','name','unit','grade','price','quantity','purchase_method')}
    obj['sales_inventory']=[item]
    with open(path,'w',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False,indent=2)
    return {'ok':True,'recorded':obj['sales_inventory']}
