from pathlib import Path
from hashlib import sha256
for n,h in (('shop_core_a','0eb031e212d6d49ea3d6cb7038eb116e77de47f94f7917d2b2c5785bc2714576'),('shop_core_b4','c57b458869a160250f74acb6ba7cf864ba7ae53093b530be95ea7a20e8bc56ec'),('shop_trial_price3','f98c5c39be1003f68bd3f37acf88d340bcc737fb4d7b2bdb9bd2fedf1656c266'),('shop_understand3','d4f3ca16af07bee0f35964378815b0b496a512c866c7557ee825a6186ccb0d50'),('shop_clearance2','80d71368c0163fdd2e162da7fb001e2c88f8c9e10b37058a8519051b4ecc09b9'),('shop_tune','756303a422d20dff9c3ff5db27805caf971df6544ebc7043210056c31c21ad47'),('shop_cgrade2','e86f05ef66a49fc4af0746d63290f25d497bc9bbdd5e41dfa19ff0d79101e451'),('shop_cpush','fc07530dd6e489b9fab4aa9031a59579b8d04a933a3bc5012882b059bccd5f0a'),('shop_cdeep','6adf3ac291ba6eb90646a6e9377d36f77023ea20ff054bd0bfa7efa7cbff7b1f'),('shop_bstep','eb0af89ec1759ff5a302e67b477f048a4704c0b04062ecadc0f6896446a80bd7'),('shop_orders2','54c22c56c38036a91ec15a3a151d0f6fd9b9dfc0c718d7c7f91b18b3cead3fdb'),('shop_sale','92bf75de3603639870df2043ef2d75cf9e4df1189d206572a0241244c74a5e0a')):
 b=Path('tools/'+n+'/logic.py').read_bytes()
 if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')
 exec(compile(b,'<'+n+'>','exec'),globals())
def run(args,kit):return _core(args,kit)
