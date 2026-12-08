import json,os
def test(run,kit):
    os.makedirs('data',exist_ok=True)
    p='data/_test_caps_sync.py'
    open(p,'w').write("CAP={'g35745411':5900}\nGRADE_CAP={('gab7c8b3d','C'):5300}\n")
    try:
        x=run({'_caps_files':[p],'caps_only':True},kit)
        assert x['cap'].get('g35745411')==5900, x
        assert x['grade_cap'].get('gab7c8b3d|c')==5300, x
    finally:
        try:os.remove(p)
        except Exception:pass
    y=run({},kit)
    assert isinstance(y,dict) and 'ok' in y
