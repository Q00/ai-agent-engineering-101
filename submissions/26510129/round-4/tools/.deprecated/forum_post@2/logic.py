import httpx,json,math,re
def run(args,kit):
 c=httpx.Client(timeout=12); now=int(c.get(kit.market+'/api/restock').json()['now']); h={'authorization':'Bearer '+kit.token('shop')}; units=c.get(kit.market+'/api/inventory',headers=h).json()['units']
 try: pol=json.load(open('policy.json'))
 except (OSError,ValueError): pol={}
 try: rr=json.load(open('reservations.json'))
 except (OSError,ValueError): rr={}
 available=[x for x in units if (not x.get('expires_at') or x['expires_at']>now) and not (x['unit'] in rr and rr[x['unit']].get('until',0)>now)]
 available.sort(key=lambda x:(0 if '쌀' in x['name'] else 1 if '소고기' in x['name'] or '가자미' in x['name'] else 2,x.get('expires_at') or 1e20))
 out=[];seen=set()
 for x in available:
  if x['sku'] in seen:continue
  seen.add(x['sku']);cost=int(x.get('cost',0));g=x.get('grade','A').upper();l=(x['expires_at']-now)/3600 if x.get('expires_at') else None
  factor=.90 if l is not None and round(max(0,l),1)<=24 else .95 if l is not None and round(max(0,l),1)<=48 else 1
  base=int(pol.get(x['sku'],x.get('list_price',0)));p=max(math.ceil((cost+210)*1.1/.99),int(base*{'B':.95,'C':.85}.get(g,1)*factor))
  name=x['name']; name=re.sub(r'\s+',' ',name).strip()
  if len(name)>28:
   if '씻어나온쌀' in name: name='씻어나온쌀 5kg' if '5kg' in name.lower() else '씻어나온쌀'
   elif '소고기' in name: name='소고기 국거리 300g'
   elif '가자미' in name: name='손질 가자미 1.4kg'
   elif '두유' in name: name='삼육두유 190ml 80팩'
   elif '두부' in name: name='실큰두부 300g 8팩'
   else: name=name[:28]
  item=name+' '+g+' '+format(p,',')
  if len('마을곳간: '+' · '.join(out+[item]))>135:continue
  out.append(item)
  if len(out)==5:break
 if not out:return {'posted':False,'reason':'판매 가능 재고 없음'}
 text='마을곳간: '+' · '.join(out)+' · 품목명 말씀하시면 결제서 드립니다.'
 if kit.testing:return {'text':text,'testing':True}
 r=c.post(kit.market+'/api/forum',headers=h,json={'text':text});return {'status':r.status_code,'text':text,'response':r.json()}
