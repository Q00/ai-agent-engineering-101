def test(run,kit):
 import json
 with open('test_o18_labels.json',encoding='utf-8') as f: d=json.load(f)
 assert isinstance(d,dict)
