from pathlib import Path
import re
def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text()
 s=s.replace('import json,re,time,math','import json,re,time,math,uuid,fcntl,os')
 point="  groups={'운동화'"
 code='''  # 명확한 전체 상품명과 조건 없는 주문만 결제한다.
  if re.search(r'결제서',t) and re.search(r'보내|발급|부탁',t) and not re.search(r'말고|제외|않|없으면|짧|이상|이하|미만|초과|조건|또는|거나|혹은|아니면|확인하고|확인 후|원\\s*(?:까지|정도)',t):
   matches=[u for u in units if u.get('name') and u['name'] in t and info(u)]
   if len({u.get('sku') for u in matches})==1:
    path='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
    with open(path,'r+',encoding='utf8') as f:
     fcntl.flock(f,fcntl.LOCK_EX); L=json.load(f)
     for u in matches:
      uid=u.get('unit'); ex=u.get('expires_at'); g=u.get('grade'); c=u.get('cost')
      if not uid or uid in L or uid in held or g not in ('A','B','C') or not ((isinstance(ex,(int,float)) and ex>now) or (u.get('kind')=='goods' and ex is None)):continue
      grades=re.findall(r'([ABC])\\s*등급',t,re.I)
      if grades and (len(set(x.upper() for x in grades))!=1 or g.upper()!=grades[0].upper()):continue
      md=p.get(u.get('sku'),{}).get(g,{}); med=md.get('price') if isinstance(md,dict) else None
      price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2)); urgent=p.get('_urgent_units',{}).get(uid)
      if isinstance(ex,(int,float)) and 0<ex-now<=43200 and isinstance(urgent,int) and urgent*99>21000:price=urgent
      d=int(now); cid='co-'+uuid.uuid4().hex[:12]; Y={'id':cid,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':args.get('task_id') or 't-'+uuid.uuid4().hex[:12],'currency':'credits','iat':d,'unit':uid,'warranty_hours':0,'cert':u.get('cert'),'claim':g}; Z=kit.sign_jwt(Y,'shop'); L[uid]=[cid,d]; f.seek(0);json.dump(L,f,ensure_ascii=False);f.truncate();f.flush();os.fsync(f.fileno())
      return {'reply':info(u)+' 결제서를 보내드립니다. 보관·포장 상태는 확인하지 않았습니다.','state':'completed','data':{'checkout_jwt':Z,'payload':Y}}
'''
 if point not in s:raise ValueError('missing insertion point')
 s=s.replace(point,code+point);compile(s,'candidate','exec'); dest='test_s51_narrow.py' if kit.testing else 'test_handler_choice_logic.py';Path(dest).write_text(s);return {'length':len(s),'path':dest}
