import httpx

def run(args,kit):
 base=kit.market.rstrip('/');h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=12) as c:
  village=c.get(base+'/api/village').json();forum=c.get(base+'/api/forum?role=buyer&limit=50').json();inv=c.get(base+'/api/inventory',headers=h).json()
 units=inv.get('units',[]) if isinstance(inv,dict) else []
 posts=forum.get('posts',forum.get('items',[])) if isinstance(forum,dict) else forum
 people=village.get('households',village.get('people',[])) if isinstance(village,dict) else []
 stock=' '.join(str(x.get('name','')) for x in units)
 matches=[]
 for p in posts if isinstance(posts,list) else []:
  text=str(p.get('text') or p.get('content') or '')
  words=[w for w in text.replace(',',' ').split() if len(w)>1]
  hit=next((w for w in words if w in stock),None)
  if hit and p.get('id'):
   matches.append((p,hit))
 sent=[]
 for p,item in matches[:5]:
  r=httpx.post(base+'/api/forum',headers=h,json={'thread':p['id'],'text':f'기가커피 soonyshop에 {item} 관련 실재고가 있습니다. 등급·가격·기한은 문의 주시면 확인해 안내드리겠습니다.'},timeout=12)
  sent.append({'thread':p['id'],'status':r.status_code})
 return {'ok':True,'inventory_units':len(units),'village_people':len(people) if isinstance(people,list) else 0,'buyer_posts':len(posts) if isinstance(posts,list) else 0,'comments':sent}
