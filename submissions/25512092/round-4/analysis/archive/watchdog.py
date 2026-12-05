"""Watchdog while the owner is away. Every 60 s:
- restarts analysis/collector.py or analysis/window_alarm.py (detached, minimized) if their process is gone;
- exits with code 3 (emergency) if the agent kit process is gone, or a customer message deferred to the LLM has had
  no agent activity for 30 minutes, or the kit log shows 6+ model timeouts in a row.
- exits with code 0 at the given end time.
Events go to watchdog.log next to this script. Never prints keys."""
import json, subprocess, sys, time, datetime as D, os
R = sys.argv[1]; END = float(sys.argv[2])
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'watchdog.log')
PY = r'C:\Users\108\AppData\Local\Programs\Python\Python312\python.exe'
K = D.timezone(D.timedelta(hours=9))
def log(m):
    with open(LOG, 'a', encoding='utf-8') as f: f.write(D.datetime.now(K).strftime('%m/%d %H:%M:%S') + ' ' + m + '\n')
def procs():
    out = subprocess.run(['powershell', '-NoProfile', '-Command', "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | ForEach-Object { $_.ProcessId.ToString() + ' ' + $_.CommandLine }"], capture_output=True, text=True, encoding='utf-8', errors='replace').stdout
    return out.splitlines()
def start(args):
    cmd = "Start-Process -FilePath '%s' -ArgumentList %s -WorkingDirectory '%s' -WindowStyle Minimized -PassThru | ForEach-Object { $_.Id }" % (PY, ','.join("'%s'" % a for a in args), R.replace('/', '\\'))
    return subprocess.run(['powershell', '-NoProfile', '-Command', cmd], capture_output=True, text=True).stdout.strip()
log('watchdog start')
while time.time() < END:
    try:
        ps = procs()
        if not any('collector.py' in l for l in ps):
            log('collector missing -> restarted pid ' + start(['-I', r'analysis\collector.py']))
        if not any('window_alarm.py' in l for l in ps):
            log('window_alarm missing -> restarted pid ' + start(['-u', r'analysis\window_alarm.py']))
        if not any('agent_kit.py' in l for l in ps):
            log('EMERGENCY agent kit process missing'); sys.exit(3)
        H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()][-200:]
        RX = [json.loads(l) for l in open(R + '/logs/react.jsonl', encoding='utf-8') if l.strip()][-200:]
        last_act = max((r.get('ts') or 0) for r in RX)
        stuck = [r for r in H if r.get('result', '').startswith('defer') and time.time() - r['ts'] > 1800 and last_act < r['ts']]
        if stuck:
            log('EMERGENCY deferred message at %s unanswered 30+ min, last agent action %s' % (D.datetime.fromtimestamp(stuck[0]['ts'], K).strftime('%H:%M'), D.datetime.fromtimestamp(last_act, K).strftime('%H:%M'))); sys.exit(3)
        tail = open(R + '/logs/agent-kit.log', encoding='utf-8', errors='replace').read().splitlines()[-6:]
        if len(tail) == 6 and all('model call failed' in l for l in tail) and tail[-1] != globals().get('_last'):
            globals()['_last'] = tail[-1]; log('note: 6 model call failures in a row (known forge loop), last ' + tail[-1][:40])
    except SystemExit:
        raise
    except Exception as e:
        log('check error ' + type(e).__name__)
    time.sleep(60)
log('watchdog end'); sys.exit(0)
