from pathlib import Path
p=Path('measure_pool.py')
s=p.read_text().replace("    stock=list(read('stock')['units'].values())","""    path=max((p for p in (Path('stock'),Path('live_stock')) if p.is_file()),key=lambda p:p.stat().st_mtime_ns)
    snapshot=read(path)['units']
    stock=list(snapshot.values()) if isinstance(snapshot,dict) else snapshot""")
s=s.replace("    info=dict(ts=now,", """    stock_only=hashlib.sha256(json.dumps(sorted((u['unit'],u['sku'],u['grade']) for u in stock if u.get('grade') and u['unit'] not in paid and u['unit'] not in expiry and (u.get('expires_at') or END+1)>now and reserved.get(u['unit'],{}).get('until',0)<=now)).encode()).hexdigest()[:16]
    info=dict(stock_only=stock_only,stock_source=str(path),ts=now,""")
Path('measure_stock.py').write_text(s)
s=Path('runner.py').read_text().replace("INPUTS=dict(market=", "INPUTS=dict(live_stock=D/'stock.json',market=").replace("HERE/'measure_pool.py'", "HERE/'measure_stock.py'")
s=s.replace('    last=None','    last=None\n    stock_stamp=None')
s=s.replace('            if last!=stamp or time.time()-at>90 or at<opening-100<=time.time():','''            live=tuple(INPUTS[k].stat().st_mtime_ns if INPUTS[k].exists() else 0 for k in ('stock','live_stock','prices','reserved','sealed'))
            if stock_stamp!=live or (last!=stamp and time.time()-at>5) or time.time()-at>90 or at<opening-100<=time.time():''')
s=s.replace('last,at=stamp,time.time()', 'last,at,stock_stamp=stamp,time.time(),live')
s=s.replace('except Exception: traceback.print_exc()\n        time.sleep(5)','except Exception:\n            traceback.print_exc()\n            time.sleep(5)\n        time.sleep(.20)')
Path('runner_stock.py').write_text(s)
