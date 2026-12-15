"""Run calculations inside an isolated read-only mount namespace and publish data."""
import json, os, pathlib, subprocess, sys, time, traceback, fcntl
P=pathlib.Path
HERE=P(__file__).resolve().parent
M=HERE.parents[1]
A=M.parents[1]/'agent'
D=A/'data'
C=M/'cache'/'learning'
INPUTS=dict(live_stock=D/'stock.json',market=D/'market_observations.json',wake=M/'cache/window_wake.json',ledger=M/'cache/ledger_tail.jsonl',sealed=D/'archive/sealed',stock=D/'book_state.json',
    prices=D/'prices.json',reserved=D/'reserved.json',book=D/'book.jsonl',talk=A/'logs/talk.jsonl',
    demand=D/'demand.jsonl',react=A/'logs/react.jsonl',episodes=D/'harness_episodes.jsonl',
    approved=D/'refunds_approved.json',done=D/'refunds_done.json',requests=D/'standing_buy/request_state.json',
    lots=D/'standing_buy/last_lot.jsonl',quotes=D/'standing_buy/quote_observations.jsonl',price_log=D/'standing_buy/price_choices.jsonl',
    regulars=D/'regulars.json',look=D/'look.json',grades=C/'grades.jsonl',previous=C/'previous.json',old=C/'memory.json',
    predictions=C/'predictions.jsonl',errors=C/'errors.jsonl')
def run():
    command=[M/'bin/bwrap','--unshare-all','--die-with-parent','--new-session','--clearenv','--ro-bind','/usr','/usr',
        '--symlink','usr/lib','/lib','--symlink','usr/lib64','/lib64','--dir','/work','--chdir','/work',
        '--ro-bind',HERE/'measure_stock.py','/work/measure.py','--ro-bind',M/'sealed_ledger.py','/work/sealed_ledger.py']
    for name,p in INPUTS.items():
        if p.exists(): command+=['--ro-bind',p,'/work/'+name]
    t=time.monotonic()
    out=json.loads(subprocess.check_output(command+['/usr/bin/python3','-EB','measure.py'],timeout=20))
    out['total_ms']=round(1000*(time.monotonic()-t),2)
    return out
def encode(a):
    return (json.dumps(a,ensure_ascii=False,separators=(',',':'))+'\n').encode()
def publish(name,a):
    tmp=C/(name+'.tmp')
    tmp.write_bytes(encode(a))
    os.replace(tmp,C/name)
def append(p,a):
    with p.open('ab',buffering=0) as f: f.write(encode(a))
def save(out):
    info=out['info']
    now=info['ts']
    for e in out['events']:
        assert e['kind'] in ('context','after20','after180')
        append(INPUTS['episodes'],e)
    for e in out['errors']: append(INPUTS['errors'],e)
    prev=json.loads((C/'last.json').read_bytes()) if (C/'last.json').exists() else {}
    changes={i:g for i,g in out['grades'].items() if g and prev.get('grades',{}).get(i)!=g}
    if changes: append(INPUTS['grades'],dict(ts=now,changes=changes))
    if out['analysis']:
        publish('previous.json',out['analysis'])
        append(C/'analyses.jsonl',out['analysis'])
    win=info['window']
    if win and win>prev.get('win',0) and win-100<=now<min(1797260340,win+180):
        append(INPUTS['predictions'],{k:info[k] for k in ('ts','window','forecast','held','version')})
    else:
        win=prev.get('win',0)
    publish('last.json',dict(win=win,grades=out['grades']))
    publish('memory.json',out['memory'])
    publish('observation.json',info)
    append(C/'timing.jsonl',dict(ts=now,ms=out['total_ms'],compute=out['elapsed_ms'],version=info['version']))
def main():
    if '--test' in sys.argv:
        a=run()
        print(a['total_ms'],len(a['events']),len(a['memory']['settled']),len(a['memory']['visits']),len(a['info']['forecast']))
        print('charges',len(a['memory']['charges']),sum(x['storage'] or 0 for x in a['memory']['charges']))
        print('cases',str(a['info']['cases'])[:320],len(a['info']['due']))
        return
    os.umask(0o077)
    C.mkdir(exist_ok=True)
    lock=(C/'lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    last=None
    stock_stamp=None
    while time.time()<1797271800:
        try:
            stamp=tuple(p.stat().st_mtime_ns if p.exists() else 0 for k,p in INPUTS.items() if k not in ('old','previous','grades','predictions','errors'))
            try:
                opening=json.loads(INPUTS['wake'].read_bytes()).get('window',{}).get('opens_at') or 0
            except (ValueError,OSError):
                opening=0
            live=tuple(INPUTS[k].stat().st_mtime_ns if INPUTS[k].exists() else 0 for k in ('stock','live_stock','prices','reserved','sealed'))
            if stock_stamp!=live or (last!=stamp and time.time()-at>5) or time.time()-at>90 or at<opening-100<=time.time():
                save(run())
                last,at,stock_stamp=stamp,time.time(),live
        except Exception:
            traceback.print_exc()
            time.sleep(5)
        time.sleep(.20)
if __name__=='__main__': main()

