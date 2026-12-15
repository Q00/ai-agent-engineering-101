import base64,json,re,time
import httpx
S='https://market.ourolabs.ai/api/shops';P=2**256-2**32-977;N=0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141
G=(0x79be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798,0x483ada7726a3c4655da4fbfc0e1108a8fd17b448a68554199c47d08ffb10d4b8)
M=(1<<64)-1
RC=[1,0x8082,0x800000000000808a,0x8000000080008000,0x808b,0x80000001,0x8000000080008081,0x8000000000008009,0x8a,0x88,0x80008009,0x8000000a,0x8000808b,0x800000000000008b,0x8000000000008089,0x8000000000008003,0x8000000000008002,0x8000000000000080,0x800a,0x800000008000000a,0x8000000080008081,0x8000000000008080,0x80000001,0x8000000080008008]
def rot(x,k):return ((x<<k)|(x>>(64-k)))&M
def kh(m):
 b=bytearray(m);b.append(1);b.extend(b'\0'*((-len(b))%136));b[-1]|=128;a=[0]*25
 for off in range(0,len(b),136):
  for i in range(17):a[i]^=int.from_bytes(b[off+8*i:off+8*i+8],'little')
  for rc in RC:
   c=[a[x]^a[x+5]^a[x+10]^a[x+15]^a[x+20] for x in range(5)]
   d=[c[(x-1)%5]^rot(c[(x+1)%5],1) for x in range(5)]
   for i in range(25):a[i]^=d[i%5]
   x,y=1,0;t=a[1]
   for j in range(24):
    x,y=y,(2*x+3*y)%5;i=x+5*y;t,a[i]=a[i],rot(t,((j+1)*(j+2)//2)%64)
   for y in range(0,25,5):
    row=a[y:y+5]
    for x in range(5):a[y+x]=row[x]^((~row[(x+1)%5])&row[(x+2)%5])
   a[0]^=rc
 return b''.join(x.to_bytes(8,'little') for x in a[:4])
def add(a,b):
 if a is None:return b
 if b is None:return a
 x,y=a;u,v=b
 if x==u and (y+v)%P==0:return None
 l=((3*x*x)*pow(2*y,-1,P) if x==u else (v-y)*pow(u-x,-1,P))%P
 t=(l*l-x-u)%P;return t,(l*(x-t)-y)%P
def mul(k,a):
 q=None
 while k:
  if k&1:q=add(q,a)
  a=add(a,a);k>>=1
 return q
def recover(h,sig):
 if len(sig)!=65 or sig[-1] not in (0,1,27,28):raise ValueError('signature')
 r=int.from_bytes(sig[:32],'big');s=int.from_bytes(sig[32:64],'big');v=sig[-1]-(27 if sig[-1]>=27 else 0)
 if not 0<r<N or not 0<s<N:raise ValueError('range')
 a=(r**3+7)%P;y=pow(a,(P+1)//4,P)
 if y*y%P!=a:raise ValueError('point')
 if y%2!=v:y=P-y
 inv=pow(r,-1,N);q=add(mul(s*inv%N,(r,y)),mul(-int.from_bytes(h,'big')*inv%N,G))
 if q is None:raise ValueError('point')
 return '0x'+kh(b''.join(n.to_bytes(32,'big') for n in q))[-20:].hex()
def pref(m):return kh(b'\x19Ethereum Signed Message:\n'+str(len(m)).encode()+m)
def dec(s):return base64.urlsafe_b64decode(s+'='*(-len(s)%4))
def norm(s):return s.rstrip('/').removesuffix('/.well-known/agent-card.json').rstrip('/')
def run(args,k):
 try:
  with httpx.Client(timeout=6,trust_env=False) as c:
   r=c.get(S);r.raise_for_status();rows=[s for s in r.json()['shops'] if norm(s['url'])==norm(k.shop_url)]
  if len(rows)!=1:return {'ok':False,'stage':'registration'}
  p={'diagnostic_only':True,'iat':int(time.time())};j=k.sign_jwt(p,'shop');h,b,s=j.split('.');msg=f'{h}.{b}'.encode();sig=dec(s);addr=recover(pref(msg),sig);reg=rows[0]['pubkey'].lower()
  ordinary=recover(pref(k.canon(p)),base64.b64decode(k.sign(p,'shop')))
  return dict(ok=addr==reg and json.loads(dec(h))=={'alg':'EIP191','typ':'JWT'},registered=reg,recovered=addr,ordinary_sign_matches=ordinary==reg,kit_matches=k.address('shop').lower()==reg,bytes=len(j))
 except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError) as e:return {'ok':False,'stage':type(e).__name__}