"""Offline real-runner regression; no wallets, model API, signer or network.
Uses unchanged official Toolbox/Mind source via AST, exact market_read source,
latest captured market_read args, and explicitly SYNTHETIC Korean HTTP bodies.
The failing live move itself is unavailable: Mind logs only after dispatch.
"""
import argparse
import ast
from contextlib import nullcontext
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import types
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
KIT = ROOT.parents[2] / 'scripts/round4'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate', action='store_true')
    options = parser.parse_args()
    run = HERE / ('run-' + uuid.uuid4().hex[:12])
    run.mkdir()
    (run / 'logs').mkdir()
    d = run / 'tools/market_read'
    d.mkdir(parents=True)
    hashes = {}
    for name in ('logic.py', 'test.py', 'permission.yml'):
        source = ROOT / 'tools/market_read' / name
        hashes[str(source)] = hashlib.sha256(source.read_bytes()).hexdigest()
        shutil.copyfile(source, d / name)
    hashes[str(KIT/'agent_kit.py')] = hashlib.sha256((KIT/'agent_kit.py').read_bytes()).hexdigest()
    # Local httpx substitute: never imports sockets or makes real requests.
    # Korean is synthetic, not claimed to be the original missing response bytes.
    (d/'httpx.py').write_text('''class Response:
    status_code = 200
    headers = {'content-type':'text/plain; charset=utf-8'}
    text = '\\uc7ac\\uace0 \\ud655\\uc778'
class Client:
    def __init__(self, *args, **kwargs): pass
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def get(self, *args, **kwargs): return Response()
''', encoding='utf-8')
    rows = [json.loads(line) for line in (ROOT/'logs/react.jsonl').read_text(encoding='utf-8').splitlines()]
    captured = next(row for row in reversed(rows) if row.get('action') == 'market_read')
    args = captured['args']
    (run/'captured-action.json').write_text(json.dumps({'ts':captured['ts'], 'action':'market_read', 'args':args}, indent=2), encoding='utf-8')
    spec = importlib.util.spec_from_file_location('offline_forge_runner', KIT/'forge_runner.py')
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    source = (KIT/'agent_kit.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    wanted = {'Toolbox', 'Mind', 'parse'}
    nodes = [node for node in tree.body if isinstance(node,(ast.ClassDef, ast.FunctionDef)) and node.name in wanted]
    kit = types.ModuleType('offline_exact_kit_slice')
    kit.__dict__.update(dict(Path=Path, threading=threading, time=time, queue=queue, json=json, os=os,
        subprocess=subprocess, sys=sys, forge_runner=runner, RUNNER=KIT/'forge_runner.py',
        MARK=runner.MARK, TOOL_TIMEOUT=30, CONTEXT_CHARS=90000, OBS_LIMIT=6000,
        WORLD='offline', FORMAT='offline', FIXED=('write_note','sleep'), log=lambda *a:None,
        NAME=re.compile(r'[a-z][a-z0-9_]{1,40}'), shutil=shutil))
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(KIT/'agent_kit.py'),'exec'),kit.__dict__)
    class NoSigner:
        url = None
        def grant(self, *a): return None
        def revoke(self, *a): raise AssertionError('no capability exists')
    ctx = {'market':'https://market.ourolabs.ai', 'name':'offline', 'tokens':{},
           'addresses':{}, 'signer':NoSigner(), 'shop_url':None}
    toolbox = object.__new__(kit.Toolbox)
    toolbox.root, toolbox.ctx, toolbox.dir = run, ctx, run/'tools'
    toolbox.tools = {'market_read':{'dir':d,'version':2,'description':'exact copied live source','perm':{}}}
    toolbox.stats = {}
    kit.mk = types.SimpleNamespace(write_json=lambda path,data:Path(path).write_text(json.dumps(data),encoding='utf-8'))
    moves = iter([{'action':'market_read','args':args},
                  {'action':'write_note','args':{'text':'offline regression: Korean response consumed'}},
                  {'action':'sleep','args':{'seconds':30}}])
    model = types.SimpleNamespace(complete=lambda messages:json.dumps(next(moves)))
    mind = kit.Mind(run, {'max_steps':6}, model, toolbox, ctx, [])
    errors = []
    previous_hook = threading.excepthook
    threading.excepthook = lambda item:errors.append(''.join(traceback.format_exception(item.exc_type,item.exc_value,item.exc_traceback)))
    error = None
    manager = nullcontext()
    if options.candidate:
        import forge_utf8_candidate
        manager = forge_utf8_candidate.installed(kit)
    original_subprocess = kit.subprocess
    try:
        with manager:
            mind.run_once([])
    except Exception:
        error = traceback.format_exc()
    finally:
        threading.excepthook = previous_hook
    report = {'candidate':options.candidate, 'run':str(run), 'exact_source_sha256':hashes,
              'captured_action_ts':captured['ts'], 'fixture':'synthetic Korean body; exact live tool source and captured args',
              'thread_errors':errors,'exception':error,'notes_exists':(run/'notes.md').exists(),
              'restored_kit_subprocess':kit.subprocess is original_subprocess,
              'stdlib_subprocess_unchanged':kit.subprocess is subprocess}
    if options.candidate:
        assert error is None, error
        assert not errors, errors
        assert report['notes_exists'], 'official write_note was never reached'
        assert mind.notes() == 'offline regression: Korean response consumed\n'
        assert 'Your notes:\n'+mind.notes() in mind.context([])
        assert report['restored_kit_subprocess']
        report['status'] = 'GREEN'
    else:
        assert error and "'NoneType' object has no attribute 'splitlines'" in error, error
        assert any('UnicodeDecodeError' in item for item in errors), errors
        assert not report['notes_exists']
        report['status'] = 'RED_REPRODUCED'
    for path, digest in hashes.items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest, 'source mutated during probe'
    (run/'receipt.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))

if __name__ == '__main__':
    main()
