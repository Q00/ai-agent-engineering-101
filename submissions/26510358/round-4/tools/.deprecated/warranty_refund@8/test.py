def test(run, kit):
    result = run({'mode': 'refund', 'order': 'test-order'}, kit)
    assert result['ok'] is False and result['warranty_ready'] is False
    assert result['error'] == 'refund_not_implemented_fail_closed' and result['order'] == 'test-order'
    for order in (None, '', '  ', {'price': 1, 'buyer': 'unverified'}):
        result = run({'mode': 'refund', 'order': order}, kit)
        assert result['ok'] is False and result['error'] == 'invalid_order' and result['warranty_ready'] is False
    result = run({'mode': 'invalid'}, kit)
    assert result['ok'] is False and result['warranty_ready'] is False
    for value in (None, [], 'refund', 123):
        result = run(value, kit)
        assert result['ok'] is False and result['error'] == 'invalid_args' and result['warranty_ready'] is False
    result = run({'mode':'discover','entity':'unknown'}, kit)
    assert result['error'] == 'invalid_entity' and result['warranty_ready'] is False
