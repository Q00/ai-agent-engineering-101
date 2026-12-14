from logic import validate

def test(run,kit):
    validate({'op':'cash'})
    try:validate({'op':'buy'})
    except ValueError:return
    raise AssertionError('direct calls only read shop cash')
