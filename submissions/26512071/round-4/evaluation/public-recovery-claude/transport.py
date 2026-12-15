"""Owned shop transport: one detached quick tunnel for 18940 plus one-shot health.

Root cause this guards against: a trycloudflare quick-tunnel hostname can be
deleted at Cloudflare's edge while the local cloudflared connector still reports
readyConnections=1 and its own /quicktunnel hostname. Local health is therefore
not public health; only public DNS + an edge round trip prove reachability.

  python transport.py tunnel   # start a NEW detached tunnel, wait until public
  python transport.py health   # one-shot: DoH status, edge card, connector

Never kills anything. No credentials are read here.
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
STATE = OUT / 'tunnel.json'
METRICS = '127.0.0.1:20250'
LOCAL = 'http://127.0.0.1:18940'
CARD = '/.well-known/agent-card.json'


def get_json(url, timeout=15):
    req = urllib.request.Request(url, headers={'User-Agent': 'kimchyoungman-transport/1'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode('utf-8'))


def doh_status(host):
    """Google DoH A-record status: 0 NOERROR (with answers), 3 NXDOMAIN."""
    _, d = get_json('https://dns.google/resolve?name=%s&type=A' % host)
    return dns_ok(d), d.get('Status')


def dns_ok(doh):
    return doh.get('Status') == 0 and any(a.get('type') == 1 for a in doh.get('Answer') or [])


def connector(metrics=METRICS):
    _, q = get_json('http://%s/quicktunnel' % metrics, 5)
    _, r = get_json('http://%s/ready' % metrics, 5)
    return {'hostname': q.get('hostname') or None, 'ready_connections': r.get('readyConnections'),
            'connector_id': r.get('connectorId')}


def public_ok(url):
    """The edge must serve exactly the card the local runtime serves."""
    try:
        code, card = get_json(url.rstrip('/') + CARD, 20)
        return code == 200 and card == get_json(LOCAL + CARD, 10)[1]
    except Exception:
        return False


def process_birth(pid):
    ps = ("$p=Get-CimInstance Win32_Process -Filter 'ProcessId=%d';"
          "if($p){[Math]::Round(($p.CreationDate.ToUniversalTime()-[datetime]'1970-01-01').TotalSeconds,4);$p.CommandLine}" % pid)
    out = subprocess.run(['powershell.exe', '-NoProfile', '-Command', ps], capture_output=True, text=True).stdout.splitlines()
    return (float(out[0]), out[1]) if len(out) >= 2 else (None, None)


def spawn_detached(cmdline, cwd):
    """Win32_Process.Create: the child is owned by WMI, not this shell's job, so it outlives Claude."""
    ps = ("$r=Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments "
          "@{CommandLine=%s;CurrentDirectory=%s};$r.ReturnValue;$r.ProcessId"
          % ("'" + cmdline.replace("'", "''") + "'", "'" + str(cwd).replace("'", "''") + "'"))
    out = subprocess.run(['powershell.exe', '-NoProfile', '-Command', ps], capture_output=True, text=True).stdout.split()
    if len(out) < 2 or out[0] != '0':
        raise RuntimeError('Win32_Process.Create failed: %r' % out)
    return int(out[1])


def tunnel():
    exe = r'C:\Program Files (x86)\cloudflared\cloudflared.exe'
    log = OUT / ('cloudflared-18940-%s.log' % time.strftime('%Y%m%dT%H%M%S'))
    cmd = '"%s" tunnel --no-autoupdate --metrics %s --logfile "%s" --url %s' % (exe, METRICS, log, LOCAL)
    pid = spawn_detached(cmd, ROOT)
    birth, cmdline = process_birth(pid)
    host = None
    for _ in range(60):
        try:
            c = connector()
            if c['hostname'] and c['ready_connections']:
                host = c['hostname']
                break
        except Exception:
            pass
        time.sleep(2)
    if not host:
        raise SystemExit('tunnel pid %s never became ready' % pid)
    url = 'https://' + host
    public = False
    for _ in range(45):
        if doh_status(host)[0]:
            public = True
            break
        time.sleep(4)
    rec = {'pid': pid, 'birth': birth, 'cmdline': cmdline, 'metrics': METRICS, 'log': str(log.relative_to(ROOT)),
           'public_url': url, 'connector': connector(), 'dns_public': public,
           'started_at': time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    STATE.write_text(json.dumps(rec, indent=2), encoding='utf-8')
    print(json.dumps(rec))
    return rec


def health():
    t = json.loads(STATE.read_text(encoding='utf-8'))
    host = t['public_url'].split('//', 1)[1]
    try:
        c = connector(t['metrics'])
    except Exception as e:
        c = {'error': type(e).__name__}
    ok_dns, status = doh_status(host)
    birth, _ = process_birth(t['pid'])
    rec = {'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'public_url': t['public_url'],
           'tunnel_pid': t['pid'], 'tunnel_alive_same_birth': birth is not None and abs(birth - t['birth']) < 0.01,
           'connector': c, 'connector_hostname_matches': c.get('hostname') == host,
           'doh_status': status, 'dns_public': ok_dns, 'public_card_ok': public_ok(t['public_url'])}
    rec['healthy'] = all([rec['tunnel_alive_same_birth'], rec['connector_hostname_matches'], ok_dns, rec['public_card_ok']])
    print(json.dumps(rec))
    return rec


if __name__ == '__main__':
    {'tunnel': tunnel, 'health': health}[sys.argv[1]]()
