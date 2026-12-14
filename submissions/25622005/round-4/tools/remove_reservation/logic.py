import json

def run(a,k):
 unit=str(a.get('unit',''))
 if k.testing:
  return {'unit':unit,'reservations':{},'testing':True}
 p='reservations.json'
 try:
  with open(p,encoding='utf8') as f: data=json.load(f)
 except Exception: data={}
 if isinstance(data,list): data=[x for x in data if str(x.get('unit',''))!=unit]
 elif isinstance(data,dict): data.pop(unit,None)
 with open(p,'w',encoding='utf8') as f: json.dump(data,f,ensure_ascii=False)
 return {'unit':unit,'reservations':data}
