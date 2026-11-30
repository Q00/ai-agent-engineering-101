import json
def run(args,kit):
 with open('test_inventory_diag.json' if kit.testing else 'inventory_diag.json') as f: d=json.load(f)
 j=next(v['json'] for k,v in d.items() if k.endswith('/api/inventory'))
 return {'restock':j.get('restock'),'balance':j.get('balance')}
