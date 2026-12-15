def test(run,kit):
 import re
 pattern=r'(?<![\d.])1\s*개(?=\s*(?:에\s*대한|를|만|구매|주문|결제|$))'
 assert re.sub(pattern,'한 개','그 상품 1개에 대한 결제서')=='그 상품 한 개에 대한 결제서'
 assert re.sub(pattern,'한 개','과자 11개입')=='과자 11개입'
 assert re.sub(pattern,'한 개','과자 1개입')=='과자 1개입'
