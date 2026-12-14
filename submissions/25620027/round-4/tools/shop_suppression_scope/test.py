from logic import active_suppression,suppress_scope

def test(run,kit):
    blocked='G634cbcf6'; substitute='G00000001'; other='G00000002'
    control={'starts_at':90}
    snapshot={'mode':'operating','condition':'active','starts_at':90,'at':100,
              'suppress':{blocked:{'checkouts_6h':10,'settled_6h':0},
                          other:{'checkouts_6h':10,'settled_6h':1}}}
    eligible=active_suppression(snapshot,control,101)
    assert eligible=={blocked}
    assert not active_suppression(dict(snapshot,condition='visit_conversion_lower'),control,101)
    assert not active_suppression(snapshot,control,701)
    stock=[{'sku':blocked,'unit':'rice-one','grade':'B','status':'stock','expires_at':1902},
           {'sku':substitute,'grade':'C'},
           {'sku':substitute,'grade':'B'},{'sku':other,'grade':'A'}]
    catalog={blocked:{'category':'grain','kind':'food'},substitute:{'category':'grain'},other:{'category':'fish'}}
    a,b,g,shown,hits=suppress_scope(set(),{blocked},{'rice':[blocked]},stock,catalog,eligible,101)
    assert a==set() and b=={substitute} and g=={'rice':[substitute]} and hits=={'rice'}
    assert shown==[stock[2],stock[3]]
    assert suppress_scope(set(),{blocked},{'rice':[blocked]},[stock[0],stock[3]],catalog,eligible,101)[2]=={'rice':[]}
    for grade in ('A','B','C'):
        rows=[dict(stock[0],grade=grade),*stock[1:]]
        a,b,g,shown,hits=suppress_scope({blocked},{blocked},{'rice':[blocked]},rows,catalog,eligible,101)
        assert (a,b,g,hits)==({blocked},{blocked},{'rice':[blocked]},set()) and shown==rows
    for ineligible in (dict(stock[0],expires_at=1901),dict(stock[0],status='sold'),
                       dict(stock[0],grade=None),dict(stock[0],unit=None)):
        a,b,g,shown,hits=suppress_scope({blocked},{blocked},{'rice':[blocked]},
                                      [ineligible,*stock[1:]],catalog,eligible,101)
        assert (a,b,g,hits)==(set(),{substitute},{'rice':[substitute]},{'rice'}) and ineligible not in shown
    assert suppress_scope({blocked},{blocked},{},stock[1:],catalog,eligible,101)[2]=={blocked:[substitute]}
    a,b,g,shown,hits=suppress_scope({blocked},{blocked,other},{'rice':[blocked],'other':[other]},
                                    stock,catalog,{blocked,other},101)
    assert (a,g,hits)==({blocked},{'rice':[blocked],'other':[]},{'other'})
