import json,ast
from pathlib import Path
def run(args,kit):
 c=['checkout_jwt','test_checkout_locks.json','grade','item','min_hours','sku','price','reply','prices.json','checkout_locks.json','archive/gen1-20261128/cutover.json','test_o18_labels.json','test_o35_expect.json','test_handler_inventory.json','test_prices.json'];Path('test_o35_config.json').write_text(json.dumps(c));p=Path('test_handler_choice_test.py');s=p.read_text().replace("__import__('json').loads",'json.loads');ast.parse(s);p.write_text(s);return {'length':len(s),'config':c}
