from logic import validate

def test(run,kit):
 to='0x'+'a'*40
 q=dict(quote='q',total=99,pay=dict(to=to,wei='990',data='0x00'))
 c=dict(credit_wei=10,market_address=to)
 assert validate(q,c,100)==(to,990,'0x00')
 for obj,cap in [(q,98),(dict(q,total=98),100)]:
  try: validate(obj,c,cap)
  except ValueError: continue
  raise AssertionError('invalid payment accepted')