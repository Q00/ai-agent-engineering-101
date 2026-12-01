from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();needle=' assert C[1][0]>=max(1,C[0][0])and C[1][1]==0,C';assert needle in s
 add=""" F();u=U['u-73ab1707af92'];assert u['unit'] not in L and u['unit'] not in H and 0<u['expires_at']-time.time()<43200
 I['units']=[u];P['_urgent_units']={u['unit']:300};F()
 d=run(a0('가자미 재고와 가격 알려주세요'),K());assert '300' in d.get('reply','') and not (d.get('data') or {}).get(Z0),d
 F();d=run(a0('가자미 결제서 보내주세요'),K());h=(d.get('data') or {}).get(Z0);assert h,d
 p=J(D64(h.split('.')[1]+'==='));assert p[A5]==300 and p[Y[0]]==u['unit'] and p[A2]==u[A4],p
 assert q(A0)[u['unit']][0]==p[Y[16]]
"""
 if '가자미 재고와 가격 알려주세요' not in s:s=s.replace(needle,add+needle);p.write_text(s)
 return {'updated':True,'length':len(s)}
