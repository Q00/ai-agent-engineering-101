from pathlib import Path
from hashlib import sha256

def test(run,k):
 x=run({'op':'archive_v10'},k);assert x['testing'] is True
 for p,h in x['sha256'].items():
  assert sha256(Path('data/response_v10_'+p+'.py').read_bytes()).hexdigest()==h==run({'part':p},k)['sha256']
 return x