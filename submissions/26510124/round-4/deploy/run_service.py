"""Load the existing private claim file, then replace this process with the shop."""
import argparse
import os
from pathlib import Path
import sys

from install_server import read_owner


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--owner-file', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('agent_args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    env = dict(os.environ, MARKET_OWNER=read_owner(args.owner_file))
    if args.check:
        # Check the actual child environment without loading the market or showing its value.
        os.execve(sys.executable, [sys.executable, '-c',
                  'import os; assert os.environ.get("MARKET_OWNER"); print("PASS: private owner loaded into child environment")'], env)
    if not args.agent_args:
        parser.error('agent arguments required')
    root = Path(__file__).resolve().parent.parent
    os.execve(sys.executable, [sys.executable, str(root / 'run_agent.py'), *args.agent_args], env)


if __name__ == '__main__':
    try:
        main()
    except ValueError as error:
        raise SystemExit(str(error))
