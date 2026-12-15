"""Fail-closed offline CLI: stdin JSON, canonical stdout JSON, no trusted adapter loaded.
Use evaluate(bundle, trusted_verifier) from reviewed Python integration for proposals.
Never accepts verifier booleans, keys or executable plugin paths from claimant JSON.
"""
import json
import sys
from refund_policy import canonical, evaluate, outcome


def main():
    try:
        raw = sys.stdin.buffer.read(1048577)
        if len(raw) > 1048576:
            raise ValueError('input exceeds offline bound')
        result = evaluate(json.loads(raw))
    except Exception:
        result = outcome('needs_review', 'malformed_input')
    sys.stdout.buffer.write(canonical(result) + b'\n')


if __name__ == '__main__':
    main()
