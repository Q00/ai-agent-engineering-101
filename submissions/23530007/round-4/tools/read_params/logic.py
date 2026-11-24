import json, httpx
def run(args, kit):
    out = {}
    try:
        out['params'] = json.load(open('ops/params.json', encoding='utf-8'))
    except Exception as e:
        out['params_err'] = str(e)
    try:
        out['restock'] = httpx.get(kit.market + '/api/restock', timeout=10).json()
    except Exception as e:
        out['restock_err'] = str(e)
    return out