from logic import patch,EDITS

def test(run,kit):
    s='EXPLICIT_GRADE_PAIR_V2\n'+'\n'.join(old for old,new in EDITS[:2]);out=patch(s)
    assert out!=s and patch(out)==out
    try:patch('')
    except ValueError:pass
    else:raise AssertionError('accepted missing baseline')
