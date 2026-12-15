"""Official @maroo-chain/viem 0.5.0 Registered event decoder; fails closed."""
from eth_abi import decode
from eth_utils import keccak
from intent import REG
TOPIC='0x'+keccak(text='Registered(uint256,string,address)').hex()
def registered(receipt,uri,owner):
    if int(receipt['status'],16)!=1:raise ValueError('Registration reverted')
    logs=[x for x in receipt['logs'] if x['address'].lower()==REG.lower() and x['topics'] and x['topics'][0].lower()==TOPIC]
    if len(logs)!=1:raise ValueError('Expected exactly one Registered event')
    log=logs[0]
    if len(log['topics'])!=3 or ('0x'+log['topics'][2][-40:]).lower()!=owner.lower():raise ValueError('Event owner mismatch')
    if decode(['string'],bytes.fromhex(log['data'][2:]))[0]!=uri:raise ValueError('Event URI mismatch')
    return int(log['topics'][1],16)
