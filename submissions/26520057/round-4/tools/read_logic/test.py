import os,tempfile
def test(run, kit):
    assert run({'name': '../x'}, kit)['error'] == 'bad name'
    r = run({'name': 'no_such_tool_zz'}, kit)
    assert r['found'] == [] and r['text'] == ''
