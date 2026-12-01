import sys,inspect
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
def run(args,kit):
 import shop.negotiation_bridge as b
 names=['local_stock_a2a','local_direct_market','local_direct_offer','local_direct_accept']
 return {n:inspect.getsource(getattr(b,n)) for n in names if hasattr(b,n)}
