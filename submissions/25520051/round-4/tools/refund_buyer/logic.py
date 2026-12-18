def run(a,k):
    to=str(a['to']);wei=int(a['wei'])
    assert to.startswith('0x') and len(to)==42 and 0<wei<=3*10**18
    if k.testing: return {'ok':True,'test':True,'to':to,'wei':wei}
    from eth_utils import to_checksum_address
    to=to_checksum_address(to)
    return {'ok':True,'tx_hash':k.pay(to,wei,'0x',role='shop'),'to':to,'wei':wei}
