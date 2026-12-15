def test(run,kit):
 assert run({'text':'Gca5eec8c B 46,860원 구매하겠습니다'},kit).get('defer') is not True
 assert run({'text':'Gca5eec8c B 46,860원 결제서를 보내 달라'},kit).get('defer') is not True
 assert run({'text':'Gca5eec8c B 46,860원 살 수 있으면 보내 주세요'},kit).get('defer') is True
