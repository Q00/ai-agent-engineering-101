import json, os

def run(args, kit):
    path='card.json'
    obj={}
    if os.path.exists(path):
        try:
            with open(path,encoding='utf-8') as f: obj=json.load(f)
        except Exception: obj={}
    obj['sales_inventory']=[{'sku':'G0176d541','name':'천일식품 햄야채볶음밥 250g x 10봉','unit':'u-cf600f2c7d12','grade':'B','qty':1,'price':8900,'purchase_method':'SKU와 구매 의사를 A2A로 보내 조건 합의 후 결제서 발급'}]
    with open(path,'w',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False,indent=2)
    return {'ok':True,'recorded':obj['sales_inventory']}
