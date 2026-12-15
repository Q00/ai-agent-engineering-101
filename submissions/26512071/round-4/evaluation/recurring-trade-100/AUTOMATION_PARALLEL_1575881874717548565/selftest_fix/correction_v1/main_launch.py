"""Parent correction transport; preserves previous request namespaces."""
from pathlib import Path
import sys
NS=Path(__file__).resolve().parent
STAGE=NS.parents[1]
sys.path.insert(0,str(STAGE))
import scope_launch_candidate as launch
launch.TEMPLATE=NS/'PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json'
launch.REQUEST=NS/'GENERATION_REQUEST.txt'
launch.MARKER_FILE=NS/'scope_candidate_gate_marker.json'
a=sys.argv[1:]
if a==['--template']:
    if launch.TEMPLATE.exists()or launch.REQUEST.exists():raise SystemExit('Refuse to overwrite an initialized request')
    raise SystemExit(launch.template())
if a==['--preflight']:raise SystemExit(launch.preflight())
if len(a)==3 and a[:2]==['--run','--parent-accepted']:
    launch.run(a[2])
else:raise SystemExit('Use --template, --preflight, or parent-approved --run')
