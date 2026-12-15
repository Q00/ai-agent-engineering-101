def test(run,kit):
 assert run({'setup':True},kit)['ok']
 assert run({'text':'환불'},kit).get('defer')
 assert run({'text':'아무 말'},kit).get('defer')
