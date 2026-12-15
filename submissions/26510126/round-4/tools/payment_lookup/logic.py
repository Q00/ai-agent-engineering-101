import re

import httpx

RPC = 'https://rpc-testnet.maroo.io'


def run(args, kit):
    tx_hash = args.get('tx_hash')
    if not isinstance(tx_hash, str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}', tx_hash):
        return {'error': 'Expected a 32-byte transaction hash'}
    with httpx.Client(timeout=5) as client:
        transaction = rpc(client, 'eth_getTransactionByHash', tx_hash)
        if transaction is None:
            return {'tx_hash': tx_hash, 'status': 'not_found'}
        receipt = rpc(client, 'eth_getTransactionReceipt', tx_hash)
    recipient = transaction.get('to')
    status = 'pending'
    if receipt is not None:
        code = receipt.get('status')
        status = {'0x1': 'succeeded', '0x0': 'failed'}.get(code, 'unknown')
    return {'tx_hash': tx_hash, 'status': status, 'from': transaction['from'], 'to': recipient, 'value_wei': str(int(transaction['value'], 16)), 'to_shop': (recipient or '').lower() == kit.address('shop').lower()}


def rpc(client, method, tx_hash):
    response = client.post(RPC, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': [tx_hash]})
    response.raise_for_status()
    payload = response.json()
    if 'error' in payload:
        raise RuntimeError(f'Maroo RPC error for {method}: {payload["error"].get("code")}')
    return payload['result']
