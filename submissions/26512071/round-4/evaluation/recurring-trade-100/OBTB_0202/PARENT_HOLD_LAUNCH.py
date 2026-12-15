"""Parent-only launcher. Installs the accepted hold guards, then starts the existing decision actor once."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE))
from parentbootstrap_helper import bootstrap_hold
from PARENT_HOLD_PACING import install as install_quote_pacing
install_quote_pacing()
import decision_transport_launch as transport
if len(sys.argv)!=4:
    raise SystemExit('maintenance-approval route-approval scope-approval required')
result=bootstrap_hold(ROOT,Path(sys.argv[1]))
if result.get('installed')is not True:
    raise SystemExit('maintenance install rejected: '+str(result.get('reason')))
transport.run(Path(sys.argv[2]),Path(sys.argv[3]))
