def test(run,kit):
 x=run({},kit);assert x['same_ast'] and x['after']<x['before']
