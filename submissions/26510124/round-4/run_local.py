#!/usr/bin/env python3
"""check/demo only: neither command calls the live kit's starter, tools or run."""
import argparse
import importlib.metadata
import json
import os
import shutil

from local_support import ROOT, load_kit, verify_vendor


def check():
    print("Official source files verified:", verify_vendor())
    for package in ("a2a-sdk", "uvicorn", "httpx", "eth-account", "coincurve"):
        print(package + ": " + importlib.metadata.version(package))
    kit = load_kit()
    print("Kit:", kit.KIT_VERSION)
    print("Fixed actions:", ", ".join(kit.FIXED))
    agent = json.loads((ROOT / "agent.json").read_text())
    cfg = agent.get("llm", {})
    from claude_model import ClaudeModel
    for role, selected in agent.get('role_models', {}).items():
        backend = selected.get('backend', selected.get('base'))
        if backend == 'claude-cli':
            ClaudeModel({'llm':selected})
        elif backend != 'market':
            raise ValueError('Unknown role model backend')
        print('Role:',role,'backend:',backend,'model:',selected.get('model'))
    print('Claude installed:',bool(shutil.which('claude')))
    print('Model/market execution: not performed. Server deploy verifies Opus before switching service.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "demo"))
    args = parser.parse_args()
    if args.command == "check":
        check()
    else:
        from offline_demo import demo
        demo()


if __name__ == "__main__":
    main()
