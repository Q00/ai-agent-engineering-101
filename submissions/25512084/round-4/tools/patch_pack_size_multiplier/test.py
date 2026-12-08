def test(run,kit):
    import re,ast
    from pathlib import Path
    p=Path('data/merchant_switch.py'); src=p.read_text(encoding='utf8')
    assert run({'mode':'dry_run'},kit)['ok']
    assert p.read_text(encoding='utf8')==src
    ns=run.__globals__; out=ns['patch'](src); assert ns['patch'](out)==out
    tree=ast.parse(out)
    nodes=[n for n in tree.body if (isinstance(n,ast.FunctionDef) and n.name=='_sizes') or (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_SIZES' for t in n.targets))]
    env={'re':re}; exec(compile(ast.Module(body=nodes,type_ignores=[]),'sizes','exec'),env)
    sizes=env['_sizes']; actual=sizes('몽베스트 2Lx6병(1팩)')
    assert actual==sizes('몽베스트 2L 6병')==sizes('2L × 6병')=={'ml':{2000.0},'병':{6.0}}
    for wrong in ('1.5L 6병','2L 12병'):
        assert any(not (v&actual.get(k,set())) for k,v in sizes(wrong).items())
    assert sizes('쌀 2kg')=={'g':{2000.0}}
