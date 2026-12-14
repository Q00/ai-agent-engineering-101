def test(run,kit):
 f=run.__globals__['amend']
 t='[아마-ZONE] 1)B등급 새청무쌀5kg 14,259 2)계란 B 100\n상세'
 rows=[{'name':'독도사랑 새청무 쌀 5kg','grade':'B','count':2,'price':14259},{'name':'독도사랑 새청무 쌀 5kg','grade':'A','count':1,'price':17654}]
 s=f(t,rows)
 assert '독도사랑 새청무 쌀 5kg' in s[:240]
 assert 'A등급 1개 17,654크레딧' in s[:240] and 'B등급 2개 14,259크레딧' in s[:240]
 assert '계란' in s and '1)B등급 새청무쌀5kg' not in s
 assert f(t,[])==t
 assert f(t,[dict(rows[0],grade='C')])==t
 assert f(t,[dict(rows[0],count=0)])==t
 assert f(t,[dict(rows[0],price=None)])==t
