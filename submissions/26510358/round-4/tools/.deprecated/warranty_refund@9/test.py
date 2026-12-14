def test(run, kit):
    for value in (None,[],123): assert run(value,kit)['error']=='invalid_args'
    assert run({'mode':'refund','order':''},kit)['error']=='invalid_order'
    assert run({'mode':'invalid'},kit)['error']=='unknown_mode'
    assert run({'mode':'discover','entity':'unknown'},kit)['error']=='invalid_entity'
