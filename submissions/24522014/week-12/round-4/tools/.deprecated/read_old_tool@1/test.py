def test(run, kit):
    assert run({'name': 'bad name!'}, kit).get('error') == 'invalid name'
    assert run({'name': ''}, kit).get('error') == 'invalid name'
    return True
