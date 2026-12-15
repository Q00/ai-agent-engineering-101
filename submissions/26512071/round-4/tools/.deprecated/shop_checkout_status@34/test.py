class R:
 status_code=200
 def __init__(s,x):s.x=x
 def json(s):return s.x
class K:
 testing=False; market='http://x'
 def token(s,r):return 't'
def test(run,kit):
 assert run({'text':'김치 구매','data':{'sku':'G02f9f99c','intent':'buy'},'task_id':'t'},type('T',(),{'testing':True})())['testing']
 out=run({'text':'생선 가격 알려줘'},K()); assert out['state']=='completed' and out['available'] is False
 out=run({'text':'G02f9f99c G0026722f 가격 정보만','data':{'sku':'G02f9f99c'}},K()); assert out['state']=='input_required'
 assert run({'text':'견과 문의'},K())['available'] is False
