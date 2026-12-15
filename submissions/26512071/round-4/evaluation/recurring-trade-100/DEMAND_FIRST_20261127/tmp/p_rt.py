import sys
p = sys.argv[1]; s = open(p, encoding='utf-8').read()


def rep(a, b):
    global s
    assert s.count(a) == 1, (a[:70], s.count(a))
    s = s.replace(a, b)


rep("""              and a['runtime_sha256'] == _sha(root / 'recurring_trade_runtime.py')
""", """              and a['runtime_sha256'] == _sha(root / 'recurring_trade_runtime.py')
              and isinstance(a['demand_facts_sha256'], str)                 # demand dependency pinned with runtime
              and a['demand_facts_sha256'] == _sha(root / 'demand_facts.py')
""")
rep("""    dfirst = (_json(Path(root) / LEASE) or {}).get('demand_first')
    if isinstance(dfirst, dict):                            # demand-first review: reject-only, after the call is spent
        import demand_facts
        why = demand_facts.validate_demand_match(args.get('demand_match'), args, dfirst)
""", """    lease = _json(Path(root) / LEASE) or {}
    dfirst = lease.get('demand_first')
    if lease.get('demand_review') is True or 'demand_first' in lease:   # demand review: reject-only, call is spent
        import demand_facts                                 # no authenticated same-quote bridge exists: always holds
        why = (demand_facts.validate_demand_match(args.get('demand_match'), args, dfirst, None, None, None)
               if isinstance(dfirst, dict) else 'demand_marker_missing')
""")
rep("""        json.dump({'at': now(), 'pid': os.getpid()}, f)
""", """        json.dump(dict({'at': now(), 'pid': os.getpid()}, **({'demand_review': True} if demand is not None else {})), f)
""")
open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched rt')
