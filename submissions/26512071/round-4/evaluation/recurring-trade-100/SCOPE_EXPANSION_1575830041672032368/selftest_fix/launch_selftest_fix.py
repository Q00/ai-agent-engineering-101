"""Independent request namespace; imported launcher function globals rebound explicitly.
Parent only: --run consumes no generation slot until an actual official forge action.
This helper never approves correction or run; source launcher remains byte-identical.
"""
from pathlib import Path
import sys
NS = Path(__file__).resolve().parent
STAGE = NS.parent
sys.path.insert(0, str(STAGE))
import scope_launch_candidate as L
L.TEMPLATE = NS / 'PARENT_CANDIDATE_LAUNCH_APPROVAL_TEMPLATE.json'
L.REQUEST = NS / 'GENERATION_REQUEST.txt'
L.MARKER_FILE = NS / 'scope_candidate_gate_marker.json'

def main():
    args = sys.argv[1:]
    if args == ['--template']:
        if L.TEMPLATE.exists() or L.REQUEST.exists():
            raise SystemExit('refused: namespace already initialized; do not overwrite nonce/approval/request')
        return L.template()
    if args == ['--preflight']:
        return L.preflight()
    if len(args) == 3 and args[:2] == ['--run', '--parent-accepted']:
        return L.run(args[2])
    raise SystemExit('use --template | --preflight | --run --parent-accepted PATH (PARENT ONLY)')

if __name__ == '__main__':
    sys.exit(main())
