from logic import compare

def test(run,kit):
 r=compare([dict(name='x',url='https://x',pubkey='0xAB')],'x','https://x','0xab'); assert r['listed'][0]['wallet_match'] and r['listed'][0]['url_match']