import json,time,base64,math,importlib.util,httpx
from pathlib import Path
from unittest.mock import patch
def test(run,kit):
 Z0,A0,A1,A2,A3,A4,A5,A6,*X=json.loads(Path('test_c.json').read_text())
 Y=X[7:];X=X[:7]
 J=json.loads;Q=Path;M=time.monotonic;q=lambda p:J(Q(p).read_text());a0=lambda t:{'text':t,'task_id':'x'};g=dict.get;N=lambda x:isinstance(x,T);D=json.dumps;E64=base64.urlsafe_b64encode;D64=base64.urlsafe_b64decode
 snapshot=q('test_checkout_snapshot.json');I=snapshot['inventory'];U={u[Y[0]]:u for u in I['units']}
 P,L,H,B,E=(snapshot[k] for k in ('prices','locks','held','labels','expect'))
 R=snapshot['rows'];assert len(R)>=117
 class Response:
  def json(self):return I
  def raise_for_status(self):pass
 r=Response()
 S=importlib.util.spec_from_file_location('x',Y[20]);V=importlib.util.module_from_spec(S);S.loader.exec_module(V)
 class K:
  testing=True;market=kit.market;name=kit.name;shop_url=kit.shop_url
  def token(self,z):return'x'
  def sign_jwt(self,y,z):return'x.'+E64(D(y).encode()).decode().rstrip('=')+'.x'
 C=[[0,0],[0,0]];T=int,float;missing=[]
 def F():
  for h,o in zip((*X[5:],A0),(I,P,L)):Q(h).write_text(D(o))
 with patch.object(httpx,'get',return_value=r):
  F()
  d=run(a0(Y[22]),K());assert Y[23]in d.get('reply','')and not g(g(d,Y[15])or{},Z0),d
  for i,r in enumerate(R):
   a=g(B,str(i),[]);a=[a]if type(a)is str else a
   live_right=False
   for k,f in enumerate((V.run,run)):
    F()
    s=M();d=f(a0(g(r,Y[14],'')),K());t=M()-s;j=q(A0);h=g(g(d,Y[15])or{},Z0)
    if not h:
     assert j==L
     if k==1 and live_right:missing.append(i)
     continue
    p=J(D64(h.split('.')[1]+'==='));l=g(p,Y[0]);u=g(U,l,{});e=g(u,Y[1]);c=g(u,Y[2]);b=g(p,A5,0);z=g(E[Y[8]],str(i),{});n=g(u,Y[3],'').replace(' ','');w=g(d,A6,'');m=time.time()
    v=i in E[Y[7]]and u and p[A2]in a and g(u,A4)==p[A2]and l not in L and l not in H and N(c)and(b>=math.ceil((c+210)/.99)or N(e)and 0<e-m<43200 and g(g(P,Y[12],{}),l)==b and b*99>21000)and(N(e)and e>m or e is None and g(u,Y[5])==Y[6])and g(p,Y[17])==g(u,A1)and g(p,Y[4])==g(u,Y[4])and g(j,l,[0])[0]==g(p,Y[16])and{x:y for x,y in j.items()if x!=l}==L and t<20
    v=v and all(not g(z,x)or y==z[x]for x,y in[(A4,p[A2]),(A1,g(u,A1)),(A5,b)])and all(all(x in t for x in g(z,k,[]))for k,t in[(Y[3],n),(A6,w)])and all(x not in n for x in g(z,Y[11],[]))and(not g(z,Y[9])or'없'in w or'확인되지 않'in w)and(not g(z,A3)or N(e)and e-m>=z[A3]*3600)and(not g(z,Y[10])or N(e)and abs((e-m)/3600-(z[Y[10]]-(m-float(r[Y[13]]))/3600))<=.2)
    C[k][not v]+=1
    if k==0:live_right=bool(v)
    if k==1 and live_right and not v:missing.append(i)
  F();u=dict(next(iter(U.values())));u.update({'unit':'test-synthetic-flounder-unique','sku':'test-flounder','name':'가자미','grade':'C','cost':1000,'expires_at':time.time()+3600});assert u['unit'] not in L and u['unit'] not in H
  I['units']=[u];P['_urgent_units']={u['unit']:300};F()
  d=run(a0('가자미 재고와 가격 알려주세요'),K());assert '300' in d.get('reply','') and not (d.get('data') or {}).get(Z0),d
  F();d=run(a0('가자미 결제서 보내주세요'),K());h=(d.get('data') or {}).get(Z0);assert h,d
  p=J(D64(h.split('.')[1]+'==='));assert p[A5]==300 and p[Y[0]]==u['unit'] and p[A2]==u[A4],p
  assert q(A0)[u['unit']][0]==p[Y[16]]
 assert not missing,(C,missing)
 assert C[1][0]>=max(1,C[0][0])and C[1][1]==0,C
