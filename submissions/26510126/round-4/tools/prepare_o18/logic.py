import json,httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status()
 inv=r.json(); rows=[]
 for line in open('logs/talk.jsonl'):
  try: z=json.loads(line)
  except ValueError: continue
  if float(z.get('ts',0))>=1795867200: rows.append({'ts':z.get('ts'),'text':z.get('text','')})
 with open('test_o18_inventory.json','w') as f: json.dump(inv,f,ensure_ascii=False)
 if 'labels' in args:
  with open('test_o18_labels.json','w') as f: json.dump(args['labels'],f,ensure_ascii=False)
 return {'count':len(rows),'rows':rows,'units':len(inv.get('units',[]))}
