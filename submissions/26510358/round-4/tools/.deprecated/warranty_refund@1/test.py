def test(run, kit):
    result = run({'mode': 'refund', 'order': 'test-order'}, kit)
    assert result['ok'] is False
    assert result['warranty_ready'] is False
    assert result['error'] == 'refund_not_implemented_fail_closed'
    assert run({'mode': 'invalid'}, kit)['ok'] is False
