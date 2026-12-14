def test(run, kit):
    for order in ('test-order', None, {'price': 1, 'buyer': 'unverified'}):
        result = run({'mode': 'refund', 'order': order}, kit)
        assert result['ok'] is False
        assert result['warranty_ready'] is False
        assert result['error'] == 'refund_not_implemented_fail_closed'
        assert result['order'] == order
    result = run({'mode': 'invalid'}, kit)
    assert result['ok'] is False and result['warranty_ready'] is False
    result = run(None, kit)
    assert result['ok'] is False and result['error'] == 'invalid_args' and result['warranty_ready'] is False
    for value in ([], 'refund', 123):
        result = run(value, kit)
        assert result['ok'] is False and result['warranty_ready'] is False
