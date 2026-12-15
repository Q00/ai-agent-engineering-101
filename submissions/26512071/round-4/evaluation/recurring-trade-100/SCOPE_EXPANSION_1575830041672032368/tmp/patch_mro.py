from pathlib import Path
S = Path(__file__).resolve().parents[1]


def rep(p, old, new):
    t = p.read_text(encoding='utf-8')
    assert t.count(old) == 1, (p.name, old[:70])
    p.write_text(t.replace(old, new), encoding='utf-8')


rep(S / 'make_candidate.py', """MR_NEW = \"\"\"            if name in ('scope_restock_100a', 'scope_snapshot_read'):   # SCOPE CANDIDATE: owned route only
                import recurring_trade_runtime
                return recurring_trade_runtime.scope_call(self.root, name, args, super().call, kit.log)
""", """MR_NEW = \"\"\"            if name == 'scope_snapshot_read':      # SCOPE CANDIDATE: owned read-only snapshot reader
                import recurring_trade_runtime
                return recurring_trade_runtime.scope_call(self.root, name, args, super().call, kit.log)
            if name == 'scope_restock_100a':
                # SCOPE CANDIDATE: NO admission here. The original MemoryToolbox.call -> SDK Toolbox.call -> self.run
                # chain reaches the guarded DeskToolbox.run below, which admits exactly once (stats/memory preserved).
                return super().call(name, args)
""")
rep(S / 'rt_scope_block.py', "    _write_atomic(root / SCOPE_EXEC_RESULT, {'session_id': b['session_id'], 'tool_result': _public(r),",
    "    _write_atomic(root / SCOPE_EXEC_RESULT, {'session_id': b['session_id'], 'tool_result': _public(r),\n"
    "                                             'ok': isinstance(out, dict) and out.get('ok') is True,")
rep(S / 'rt_scope_block.py', "            return dict(rec, outcome='executed' if 'execution' in rec else",
    "            return dict(rec, outcome='executed' if (rec.get('execution') or {}).get('ok') is True else\n"
    "                        'execution_failed' if 'execution' in rec else")
a = S / 'actor_fixture_proc.py'
rep(a, "    base_tb = next(c for c in Tb.__mro__[1:] if 'call' in c.__dict__)\n",
    "    sdk = next(c for c in Tb.__mro__ if c.__module__ == 'agent_kit' and c.__qualname__ == 'Toolbox')\n")
rep(a, """    base_run = next(c for c in Tb.__mro__[1:] if 'run' in c.__dict__)
    with patch.object(base_tb, 'call', lambda s, n, a: executor(n, a)), \\
            patch.object(base_run, 'run', lambda s, n, m, a=None, d=None: executor(n, a)), \\""",
    """    import ops_memory
    # ONLY the terminal SDK Toolbox.run is a spy; MemoryToolbox.call and SDK Toolbox.call run unpatched
    with patch.object(sdk, 'run', lambda s, n, m, a=None, d=None: executor(n, a)), \\""")
rep(a, "        tb.root, tb.ctx, mind.root = root, {}, root\n",
    "        tb.root, tb.ctx, mind.root = root, {}, root\n        tb.tools, tb.stats, tb.dir = {}, {}, root / 'actor_toolbox'\n"
    "        tb.dir.mkdir(exist_ok=True)\n        tb.ops_memory = ops_memory.OpsMemory(root)\n")
w = S / 'test_wiring_candidate.py'
rep(w, "\nclass Migration2(T.Base):", (S / 'tmp' / 'realmro_tests.txt').read_text(encoding='utf-8') + "\nclass Migration2(T.Base):")
print('ok')
