import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path.cwd()))

def run(args, kit):
    from shop.wholesale import run as run_wholesale
    return run_wholesale(args, kit)
