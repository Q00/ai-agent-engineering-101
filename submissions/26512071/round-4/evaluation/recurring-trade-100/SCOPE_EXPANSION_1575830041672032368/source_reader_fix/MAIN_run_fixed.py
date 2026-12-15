"""Parent-only transport bootstrap matching the isolated-template preflight."""
from pathlib import Path
import sys
STAGE=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(STAGE))
import scope_launch_candidate as launch
launch.REQUEST=STAGE/'source_reader_fix/GENERATION_REQUEST.txt'
launch.run(STAGE/'source_reader_fix/PARENT_CANDIDATE_LAUNCH_ACCEPTANCE.json')
