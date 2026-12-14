def test(run,kit):
 a={'text':'원두커피 결제서 주세요','task_id':'same-task'}
 one=run(a,kit)
 assert one.get('data') and one['data'].get('unit')=='u1',one
 two=run({'text':'다시 보내 주세요','task_id':'same-task'},kit)
 assert two.get('data') and two['data'].get('unit')==one['data']['unit'],two
 assert two['data']['price']==one['data']['price'],two
 import base64,json
 token=two['data']['checkout_jwt']; parts=token.split('.')
 payload=json.loads(base64.urlsafe_b64decode(parts[1]+'='*((4-len(parts[1])%4)%4)))
 assert payload.get('claim')=='B',payload
