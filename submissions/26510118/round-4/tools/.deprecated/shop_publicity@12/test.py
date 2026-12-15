from pathlib import Path
from hashlib import sha256
from logic import _close,_base,END,OLD,REFUND
def test(run,kit):
 b=Path('data/owner_code/shop_publicity.bodytest73.py').read_bytes()
 assert sha256(b).hexdigest()=='5a088c4f9a67960a31eb994984e829b9d0c3937adeaff3be1114adf174ce3b42'
 n={};exec(compile(b,'<test>','exec'),n)
 make=n['make'];samples=[]
 def capture(*a,**kw):
  x=make(*a,**kw);samples.append((a,x));return x
 n['make']=capture;assert n['test'](run,kit)
 a,x=samples[0];assert '현재 A등급' in x['text'] and x['text'].endswith(OLD+END)
 c,y=samples[1];assert '현재 C등급' in y['text'] and y['text'].endswith(REFUND+END)
 d,sku,p,cat,held,rows,t=c
 z=make(d,'',p,cat,held,[],1797238088)
 assert z['ok'] and '정리 특가' in z['text'] and '현재 C등급' in z['text'] and '72시간 안 고장 나면 전액 환불' in z['text'] and z['text'].endswith(END)
 for item in (x,y,z):
  assert len(item['text'])<=160 and item['text'].count(END)==1
 assert _base(y['text']).endswith(OLD)
 assert _close(_base(z['text']),'C')==z['text']
 replay=make(d,sku,p,cat,held,[dict(at=t-601,text=y['text'],sku=sku,unit=y['unit'])],t)
 assert not replay['ok'] or replay['text']!=y['text']
 assert run({'op':'preview'},kit)['error']=='sandbox_no_publish'
 return True
