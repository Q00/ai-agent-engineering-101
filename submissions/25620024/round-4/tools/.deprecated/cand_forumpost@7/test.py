def test(run,kit):
 f=run.__globals__['amend']
 t='[아마-ZONE] 1)계란 B 100 2)취나물 B 999 3)쌀 B 200\n2) 취나물 · B등급 · 999크레딧'
 s=f(t,[{'name':'취나물','grade':'A','price':1200}])
 assert '취나물 A등급 1,200크레딧' in s and '999' not in s and '계란' in s and '쌀' in s
 s=f(t,[])
 assert '취나물' not in s and '계란' in s and '쌀' in s
 assert f('계란 있습니다',[])=='계란 있습니다'
 assert f('x'*241+'취나물',[])=='x'*241+'취나물'
