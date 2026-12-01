from pathlib import Path

def transform(s):
 a="r=httpx.get(kit.market+Y[21],headers={Y[24]:Y[25]+kit.token('shop')},timeout=7);r.raise_for_status();I=r.json();U={u[Y[0]]:u for u in I['units']}\n P,L,H,B,E=map(q,X[:5]);H=H[Y[18]]\n R=[y for x in Q(Y[19]).read_text().splitlines()if x.strip()and float(g(y:=J(x),Y[13],0))>=1795867200];assert len(R)>=117"
 b="snapshot=q('test_checkout_snapshot.json');I=snapshot['inventory'];U={u[Y[0]]:u for u in I['units']}\n P,L,H,B,E=(snapshot[k] for k in ('prices','locks','held','labels','expect'))\n R=snapshot['rows'];assert len(R)>=117\n class Response:\n  def json(self):return I\n  def raise_for_status(self):pass\n r=Response()"
 assert s.count(a)==1
 s=s.replace(a,b).replace('C=[[0,0],[0,0]];T=int,float','C=[[0,0],[0,0]];T=int,float;missing=[]')
 s=s.replace('for k,f in enumerate((V.run,run)):', 'live_right=False\n   for k,f in enumerate((V.run,run)):')
 s=s.replace('if not h:assert j==L;continue','if not h:\n     assert j==L\n     if k==1 and live_right:missing.append(i)\n     continue')
 s=s.replace('C[k][not v]+=1','C[k][not v]+=1\n    if k==0:live_right=bool(v)\n    if k==1 and live_right and not v:missing.append(i)')
 s=s.replace('assert C[1][0]>=max(1,C[0][0])and C[1][1]==0,C','assert not missing,(C,missing)\n assert C[1][0]>=max(1,C[0][0])and C[1][1]==0,C')
 compile(s,'fixture','exec');return s

def run(args,kit):
 p=Path('test_fixture_sample.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text(Path('test_handler_choice_test.py').read_text())
 s=transform(p.read_text());p.write_text(s);return {'ok':True,'bytes':len(s)}