def test(run,kit):
 assert run({'text':'조건이 맞으면 g12345678 A급 100원 구매할게요'},kit).get('defer') is True
 assert run({'text':'g12345678 A급 구매할게요'},kit).get('defer') is True
 assert run({'text':'g12345678 살래'},kit).get('defer') is True
