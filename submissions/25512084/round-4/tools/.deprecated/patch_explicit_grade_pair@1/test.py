from logic import patch,ANCHOR

def test(run,kit):
    src='def f():\n'+ANCHOR+'        return 1\n';out=patch(src);compile(out,'test','exec');assert patch(out)==out
    try:patch('')
    except ValueError:pass
    else:raise AssertionError('missing anchor accepted')
