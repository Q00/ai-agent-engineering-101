def test(run, kit):
    result = run({'mode': 'refund', 'order': 'test-order'}, kit)
    assert result['ok'] is False
    assert result['warranty_ready'] is False
    assert result['error'] == 'refund_not_implemented_fail_closed'
    assert result['order'] == 'test-order'
    result = run({'mode': 'invalid'}, kit)
    assert result['ok'] is False and result['warranty_ready'] is False
