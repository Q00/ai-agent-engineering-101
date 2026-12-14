from logic import CAP, inventory_basis, targeted_grade

def test(run, kit):
    assert CAP == 500000
    r=[{'sku':'x','unit':'a','grade':'A','cost':200000}, {'sku':'x','unit':'c','grade':'C','cost':300001}]
    assert inventory_basis(r,{'x'},1)[0] == 200000
    assert targeted_grade([{'grade':'B'},{'grade':'C'}],2) == 'long_target_ab_only'
    assert targeted_grade([{'grade':'A'},{'grade':'B'}],2) is None
