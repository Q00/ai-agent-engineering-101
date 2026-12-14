def test(run,kit):
 from types import SimpleNamespace
 assert run.__globals__['cat']('식품>계란/유제품>계란')==('식품','계란/유제품','계란')
 assert run.__globals__['cat']('식품>음료>커피/차')==('식품','음료','커피/차')
 assert run.__globals__['cat']('식품/음료/커피')==('식품/음료/커피',)
 return True