import json

def run(args, kit):
 try:
  with open('offers.json', encoding='utf-8') as f: data=json.load(f)
 except FileNotFoundError:
  return {'exists':False,'reservations':{}}
 if not isinstance(data,dict): return {'error':'invalid reservation file'}
 return {'exists':True,'reservations':data}
