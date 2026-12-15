from logic import change, check, P
def test(run,kit):
    src=P.read_text();out=change(src)
    assert change(out)==out and check(out)
    assert run({'mode':'dry_run'},kit)['applied'] is False