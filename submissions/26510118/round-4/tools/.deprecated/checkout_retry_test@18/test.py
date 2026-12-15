from pathlib import Path
from unittest.mock import patch

def test(run,k):
 real=Path.open
 def readonly(self,mode='r',*a,**kw):
  assert not any(x in mode for x in 'wax+')
  return real(self,mode,*a,**kw)
 with patch.object(Path,'open',readonly):
  old=run({'op':'expiry'},k);assert old['single']['same_unit_signed_twice'],old
  new=run({'op':'expiry','candidate':True},k);assert new['regression_pass'] and not new['deploy_ready'],new
  x=run({'op':'suite','candidate':True},k);assert len(x['passes'])==8 and not x['deploy_ready']
  top=x['failures']['topper_payment'];addr=x['failures']['seller_address']
  assert top['actual']['exact_first'] and not top['actual']['payment_hold'] and top['control']['same_second']
  assert addr['actual']['exact_first'] and not addr['actual']['public_address'] and addr['control']['public_address'] and not addr['control']['second_invoice']
