def test(run,kit):
 from Crypto.Hash import keccak
 h=keccak.new(digest_bits=256);h.update(b'');assert h.hexdigest()=='c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'
 assert '결제하지' in run({'text':'쌀 있어요?'},kit)['reply']
