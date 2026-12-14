def test(run, kit):
    result = run({'mode': 'refund', 'order': 'test-order'}, kit)
    assert result['ok'] is False
    assert result['warranty_ready'] is False
    assert result['error'] == 'refund_not_implemented_fail_closed'
    assert result['order'] == 'test-order'
    result = run({'mode': 'refund'}, kit)
    assert result['ok'] is False and result['warranty_ready'] is False
    result = run({'mode': 'invalid'}, kit)
    assert result['ok'] is False and result['warranty_ready'] is False
    result = run(None, kit)
    assert result['ok'] is False and result['error'] == 'invalid_args' and result['warranty_ready'] is False
