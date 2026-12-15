from logic import kh,recover,G,N,pref

def test(run,kit):
 assert kh(b'').hex()=='c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'
 assert kh(b'abc').hex()=='4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45'
 h=pref(b'known vector');r=G[0];s=(int.from_bytes(h,'big')+r)%N
 assert recover(h,r.to_bytes(32,'big')+s.to_bytes(32,'big')+b'\x1b')=='0x7e5f4552091a69125d5dfcb7b8c2659029395bdf'