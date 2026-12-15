from logic import patch,OLD,NEW

def test(run,kit):
    assert patch('abc\n'+OLD)=='abc\n'+NEW
    assert patch(NEW)==NEW
    for s in ('',OLD+OLD):
        try:patch(s)
        except ValueError:pass
        else:raise AssertionError('unsafe anchor')
    assert run({},kit)['ok']
