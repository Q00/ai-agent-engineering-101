"""Identity-only transaction construction. No RPC or key access."""
from eth_abi import encode
from eth_utils import keccak
REG='0x8004000000000000000000000000000000000001'
BUDGET_WEI=7*10**18  # Parent operational cap amended after explicit registration authorization; not a separate original-user quote. Prior 0.1 cap/preflight preserved.
def encode_registration(uri):
    return '0x'+(keccak(text='register(string)')[:4]+encode(['string'],[uri])).hex()
def validate(tx,uri,nonce):
    expected={'chainId','to','value','data','nonce','gas','gasPrice'}
    if set(tx)!=expected:raise ValueError('Unexpected transaction fields')
    if tx['chainId']!=450815 or tx['to']!=REG or tx['value']!=0:raise ValueError('Identity scope mismatch')
    if tx['data']!=encode_registration(uri) or tx['nonce']!=nonce:raise ValueError('Intent mismatch')
    if any(type(tx[k]) is not int for k in ['chainId','value','nonce','gas','gasPrice']):raise ValueError('Integer fields required')
    if tx['nonce']<0 or tx['gas']<=0 or tx['gasPrice']<=0 or tx['gas']*tx['gasPrice']>BUDGET_WEI:raise ValueError('Gas budget exceeded')
