from unittest.mock import patch


def test(run, kit):
    assert 'error' in run({'tx_hash': 'invalid'}, kit)
    tx_hash = '0x' + 'a' * 64
    transaction = {'from': '0x' + 'b' * 40, 'to': kit.address('shop').lower(), 'value': '0x38d7ea4c68000'}
    with patch.dict(run.__globals__, {'rpc': lambda client, method, value: transaction if method == 'eth_getTransactionByHash' else {'status': '0x1'}}):
        result = run({'tx_hash': tx_hash}, kit)
        assert result['to_shop'] and result['status'] == 'succeeded'
        assert result['value_wei'] == '1000000000000000'
    with patch.dict(run.__globals__, {'rpc': lambda client, method, value: None}):
        assert run({'tx_hash': tx_hash}, kit)['status'] == 'not_found'
