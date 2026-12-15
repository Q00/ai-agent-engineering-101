"""Verify one fixed demand collection package, then exit after one cycle."""
from pathlib import Path
from hashlib import sha256
import argparse,json,sys
p=argparse.ArgumentParser();p.add_argument('--operator',type=Path,required=True);p.add_argument('--manifest-sha256',required=True);a=p.parse_args()
base=Path(__file__).resolve().parent;raw=(base/'MANIFEST.json').read_bytes()
if sha256(raw).hexdigest()!=a.manifest_sha256:raise RuntimeError('demand package manifest changed')
m=json.loads(raw);op=a.operator.resolve(strict=True)
for name,pin in m['files'].items():
 if Path(name).name!=name or (base/name).is_symlink() or sha256((base/name).read_bytes()).hexdigest()!=pin:raise RuntimeError('demand source drift')
reader=op/'evidence/20261126-buyer-conversion/measure_conversion_readonly.py'
if sha256(reader.read_bytes()).hexdigest()!=m['reader_sha256']:raise RuntimeError('demand reader drift')
sys.path.insert(0,str(base))
import customer_demand_host
sys.argv=[str(base/'run_once.py'),'--once','--operator',str(op),'--state-dir',str(op/'runtime/customer-demand-live'),'--reader-file',str(reader),'--reader-sha256',m['reader_sha256'],'--factory-file',str(base/'customer_demand_factory.py'),'--factory-sha256',m['files']['customer_demand_factory.py'],'--native-manifest-sha256',m['native_manifest_sha256']]
customer_demand_host.main()
