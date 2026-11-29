def test(run,kit):
 import json
 assert isinstance(json.load(open('test_o18_inventory.json')).get('units'),list)
 assert isinstance(json.load(open('test_o18_labels.json')),dict)
