def test(run,kit):
 r=run({'path':'/entities/board/.well-known/agent-card.json'},kit)
 assert list(r)==['/entities/board/.well-known/agent-card.json'] and r[next(iter(r))]['status']==200
