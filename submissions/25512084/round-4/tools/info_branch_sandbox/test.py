def test(run,kit):
 r=run({},kit);assert '2,190' not in r['reply'] and '2190' in r['reply'] and 'data' not in r
 f=run.__globals__['info'];now=1000
 u={'name':'취나물','grade':'B','price':2190,'expires_at':4600}; calls=[]
 def sel(q,i,n):calls.append(1);return i
 assert '2190' in f('취나물 정보만',[u],sel,now)['reply']
 for q in ['취나물 말고','취나물 최대 1000','취나물 2000원 이하','취나물 5시간 이상','취나물 기한']:
  calls.clear();r=f(q,[u],sel,now);assert '정확히 확인하지' in r['reply'] and not calls and 'data' not in r
 assert '정확히 확인하지' in f('정보',[u,u],sel,now)['reply']
 assert '정확히 확인하지' in f('정보',[],sel,now)['reply']
 assert '정확히 확인하지' in f('정보',[dict(u,expires_at=999)],sel,now)['reply']
 def bad(*a):raise RuntimeError('failure')
 assert '정확히 확인하지' in f('정보',[u],bad,now)['reply']
