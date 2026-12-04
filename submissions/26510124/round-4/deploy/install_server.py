"""Server-side Round 4 installer; imports have no deployment side effects."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import subprocess
import tarfile
import time
import urllib.request

REMOTE = 'agent-market-week07/repo/submissions/26510124/round-4'
UNIT = 'round4-market.service'
OLD_UNIT = 'week07-market.service'
CONFIGS = {'agent.json', 'card.json', 'README.md', '.gitignore', 'requirements-lock.txt', 'requirements.txt'}
STRATEGY_JSON = {'policy.json', 'SOURCE.json', 'round3-shop-policy.json', 'round3-buyer-policy.json',
                 'round3-shop-ops-config.json', 'round3-model-profile.json','customer_repairs.json',
                 'inventory_repairs.json','checkout_restore.json'}


def allowed_source(name):
    p = PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or str(p) != name or len(p.parts) > 2:
        return False
    if len(p.parts) == 1:
        return name in CONFIGS or (p.suffix == '.py' and not p.name.startswith('.'))
    folder = p.parts[0]
    if p.name.startswith('.'):
        return False
    if folder == 'vendor':
        return p.name in {'agent_kit.py', 'cli_model.py', 'forge_runner.py', 'market_kit.py', 'maroo.py',
                          'miniapp.py', 'SOURCE.json', 'LICENSE'}
    if folder == 'strategy':
        return p.suffix == '.py' or p.name in STRATEGY_JSON
    return ((folder == 'app' and p.suffix in {'.js', '.html', '.css', '.jpg', '.png', '.svg'})
            or (folder in {'tests', 'deploy'} and p.suffix in {'.py', '.cjs'}))


def unpack(archive, expected, stage):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        raise ValueError('Archive checksum mismatch')
    with tarfile.open(archive, 'r:gz') as bundle:
        members = bundle.getmembers()
        names = [m.name for m in members]
        if len(names) > 200 or len(set(names)) != len(names) or sum(m.size for m in members) > 30_000_000:
            raise ValueError('Invalid archive size or duplicate members')
        for m in members:
            if not m.isfile() or m.size > 10_000_000 or not (allowed_source(m.name) or m.name == 'release-manifest.json'):
                raise ValueError('Archive contains a private or unsafe path')
        manifest = json.loads(bundle.extractfile('release-manifest.json').read())
        if set(manifest['files']) != set(names) - {'release-manifest.json'}:
            raise ValueError('Manifest file list mismatch')
        stage.mkdir(mode=0o700)
        for m in members:
            if m.name == 'release-manifest.json':
                continue
            raw = bundle.extractfile(m).read()
            if hashlib.sha256(raw).hexdigest() != manifest['files'][m.name]:
                raise ValueError('Source checksum mismatch')
            path = stage / m.name
            path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(raw)
    return manifest


def safe_path(root, relative):
    if not allowed_source(relative):
        raise ValueError('Not a managed source path')
    path = root / relative
    for part in (path, *path.parents):
        if part == root.parent:
            break
        if part.is_symlink():
            raise ValueError('Refusing a symlinked deployment destination')
    if path.exists() and not path.is_file():
        raise ValueError('Source destination is not a regular file')
    return path


def read_owner(env_file):
    """Read the existing private claim file as data, never as shell code."""
    try:
        lines = env_file.read_text().splitlines()
        values = [line.split('=', 1)[1].strip() for line in lines
                  if re.match(r'^\s*(?:export\s+)?MARKET_OWNER\s*=', line)]
        if len(values) != 1:
            raise ValueError()
        words = shlex.split(values[0], comments=True)
        value = words[0] if len(words) == 1 else ''
        if not value or not value.isascii() or any(ord(c) <= 32 for c in value):
            raise ValueError()
        return value
    except (OSError, ValueError):
        raise ValueError('Private market.env must contain one nonempty MARKET_OWNER; no credential was printed') from None


def unit_text(root, python, env_file, search_path):
    for value in (str(root), str(python), str(env_file), search_path):
        if any(c in value for c in ('"', '\n', '\r', '\\', '%', '$')):
            raise ValueError('Unsupported systemd path characters')
    return (f'[Unit]\nDescription=Round 4 살림채움 shop and operations\nAfter=network-online.target\n\n'
            f'[Service]\nType=simple\nWorkingDirectory={root}\n'
            f'Environment="PATH={search_path}"\nEnvironment=PYTHONUNBUFFERED=1\n'
            f'ExecStart="{python}" "{root}/deploy/run_service.py" --owner-file "{env_file}" run --app-tunnel\n'
            f'Restart=on-failure\nRestartSec=30\nKillMode=control-group\nTimeoutStopSec=45\nUMask=0077\n'
            f'StandardOutput=append:{root}/.local/service-console.log\n'
            f'StandardError=append:{root}/.local/service-console.log\n\n[Install]\nWantedBy=default.target\n')


def systemctl(*args, check=True):
    return subprocess.run(['systemctl', '--user', *args], capture_output=True, text=True, check=check)


def capture(command, path, env, cwd=None):
    with path.open('x') as stream:
        result = subprocess.run([str(x) for x in command], cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError('Preflight failed; server log: ' + str(path))


@contextmanager
def locked(root):
    with (root / '.local/deploy.lock').open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def ready(root, offset, name):
    path = root / 'logs/agent-kit.log'
    if not path.exists():
        return False

    with path.open('rb') as stream:
        stream.seek(offset); text = stream.read().decode('utf-8', errors='replace')
    # A failed app tunnel can restart the service and replace its public URL.
    # Never combine an old process's registration/awake marker with a new one.
    text = text.rsplit('[kit] agent_kit ', 1)[-1]
    matches = list(re.finditer(r'\[market\] shop joined as ' + re.escape(name)
                              + r' at (https://\S+), round 4', text))
    if not matches or '[kit] the agent is awake' not in text[matches[-1].end():]:
        return False
    match = matches[-1]
    if systemctl('is-active', UNIT, check=False).stdout.strip() != 'active':
        return False
    try:
        with urllib.request.urlopen(match[1].rstrip('/') + '/.well-known/agent-card.json', timeout=10) as response:
            card = json.load(response)
        return card.get('name') == name and card.get('roles') == ['shop']
    except (OSError, ValueError):
        return False


def check_registration(data, root, name):
    if data.get('round') != 4 or not isinstance(data.get('agents'), list):
        raise ValueError('Public market directory is not Round 4')
    owned = [a for a in data['agents'] if a.get('owner') == 'dyishappy']
    if any(a.get('name') != name for a in owned):
        raise ValueError('This account already has a different registered agent; reconcile its identity before switching')
    if any(a.get('name') == name and a.get('owner') != 'dyishappy' for a in data['agents']):
        raise ValueError('The shop name is already owned by another account')
    if owned and not (root / 'shop_wallet.key').is_file():
        raise ValueError('Registered shop exists but its Round 4 wallet is missing; do not generate a replacement')


def deploy(archive, digest, run):
    if not re.fullmatch(r'deploy-round4-\d{8}T\d{6}Z-[a-f0-9]{8}', run):
        raise ValueError('Invalid deployment ID')
    root = Path.home() / REMOTE
    if root.is_symlink():
        raise ValueError('Round 4 root must not be a symlink')
    (root / '.local').mkdir(parents=True, exist_ok=True, mode=0o700)
    with locked(root):
        return deploy_locked(root, archive, digest, run)



def check_model_desk(stage):
    agent = json.loads((stage / 'agent.json').read_text())
    profiles = [agent.get('llm', {})] + [agent.get('role_models', {}).get(r, {}) for r in ('shop', 'inventory', 'marketing')]
    if any(profile.get('base') != 'market' for profile in profiles):
        raise ValueError('Shop/inventory/marketing require professor market model profiles; existing services unchanged')
    analyst = agent.get('role_models', {}).get('analyst', {})
    if analyst.get('backend') != 'claude-cli' or analyst.get('model') != 'claude-opus-5-5':
        raise ValueError('Analyst requires the existing Claude CLI Opus profile')
    if agent.get('debugger', {}).get('enabled'):
        debugger = agent.get('role_models', {}).get('debugger', {})
        # Same backend and model as the analyst; the effort may differ (the owner set medium on 2026-12-01,
        # the level the market and stock analysts already run at).
        if (dict(debugger, effort=None) != dict(analyst, effort=None) or debugger.get('effort') not in ('medium', 'high')):
            raise ValueError('Debugger requires the same verified Claude CLI Opus profile as analyst')
    with urllib.request.urlopen('https://market.ourolabs.ai/llm/health', timeout=15) as response:
        status = json.load(response)
    if status.get('ok') is not True or not isinstance(status.get('model'), str) or not status['model']:
        raise ValueError('Market model desk is unavailable; existing services unchanged')
    print('Model desk available: ' + status['model'] + ' (health only; authenticated call follows registration)', flush=True)


def deploy_locked(root, archive, digest, run):
    stage = root / '.local/incoming' / run / 'round-4'
    manifest = unpack(archive, digest, stage)
    evidence = root / 'logs' / run; evidence.mkdir(parents=True, exist_ok=True)
    base = Path.home() / 'agent-market-week07'
    env_file = base / 'secrets/market.env'
    read_owner(env_file)
    env = dict(os.environ)
    env['PATH'] = os.pathsep.join([str(base / 'bin'), str(Path.home() / '.local/bin'), env.get('PATH', '')])
    for name in ('cloudflared', 'systemd-analyze'):
        if not shutil.which(name, path=env['PATH']):
            raise ValueError(name + ' is missing on the server; existing services unchanged')
    check_model_desk(stage)
    if systemctl('show', UNIT, '--property=LoadState', '--value', check=False).stdout.strip() == 'masked':
        raise ValueError('Round 4 service is masked; refusing to override it')
    for service in (OLD_UNIT, UNIT):
        if systemctl('show', service, '--property=LoadState', '--value', check=False).stdout.strip() == 'loaded':
            if systemctl('show', service, '--property=KillMode', '--value').stdout.strip() != 'control-group':
                raise ValueError('Cannot safely stop all child processes of service: ' + service)
    name = json.loads((stage / 'card.json').read_text())['name']
    with urllib.request.urlopen('https://market.ourolabs.ai/api/agents', timeout=15) as response:
        check_registration(json.load(response), root, name)
    venv = root / '.local/venvs' / run
    python = venv / 'bin/python'
    interpreter = shutil.which('python3.12', path=env['PATH'])
    if not interpreter:
        previous = root.parent / 'week-07/.venv/bin/python'
        interpreter = str(previous) if previous.is_file() else shutil.which('python3', path=env['PATH'])
    print('Preparing a release-specific Python environment; running services are untouched...', flush=True)
    capture([interpreter, '-c', 'import sys; assert sys.version_info >= (3, 12), "Python 3.12+ required"'],
            evidence / 'python-version.log', env)
    capture([interpreter, '-m', 'venv', venv], evidence / 'venv.log', env)
    print('Installing pinned dependencies and checking staged source; existing services are still running.', flush=True)
    capture([python, '-m', 'pip', 'install', '-r', stage / 'requirements-lock.txt'], evidence / 'dependencies.log', env)
    (stage / '.local').mkdir(exist_ok=True)
    # The only omitted test reads the archived Round 3 tree outside this source-only package.
    tests = """import unittest
from local_support import verify_vendor
verify_vendor()
def leaves(suite):
 for item in suite:
  if isinstance(item, unittest.TestSuite): yield from leaves(item)
  elif not item.id().endswith('test_extracted_function_bodies_match_recorded_round3_source'): yield item
suite=unittest.TestSuite(leaves(unittest.defaultTestLoader.discover('tests')))
result=unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
"""
    capture([python, '-c', tests], evidence / 'offline-checks.log', env, stage)
    # Verify the actual tool-free Opus response BEFORE stopping the running service.
    # Reuses this server user's CLI login; no credentials are shipped from the Mac.
    probe = """import json
from claude_model import ClaudeModel
from pathlib import Path
agent=json.loads(Path('agent.json').read_text())
model=ClaudeModel(dict(agent,llm=agent['role_models']['analyst']),root=Path.cwd())
answer=json.loads(model.complete([{'role':'system','content':'Return one JSON action with thought, action, args.'},
 {'role':'user','content':'Return write_note with args.text exactly opus-ready. Do not use tools.'}],timeout=90))
assert model.health['state']=='ok' and answer.get('action')=='write_note' and answer.get('args',{}).get('text')=='opus-ready', 'Claude CLI Opus preflight failed; run claude auth login on the server'
print('PASS: server Claude CLI Opus authenticated response; no market action')
"""
    capture([python, '-c', probe], evidence / 'opus-preflight.log', env, stage)
    capture([python, stage / 'deploy/run_service.py', '--owner-file', env_file, '--check'],
            evidence / 'owner-environment-check.log', env, stage)
    unit = Path.home() / '.config/systemd/user' / UNIT
    if unit.is_symlink() or unit.parent.is_symlink():
        raise ValueError('Refusing symlinked systemd unit')
    dropins = unit.parent / (UNIT + '.d')
    if dropins.exists() and any(dropins.iterdir()):
        raise ValueError('Existing Round 4 service overrides need inspection before deployment')
    config = unit_text(root, python, env_file, env['PATH'])
    candidate = stage / UNIT; candidate.write_text(config)
    # Check the real unit parser without requiring not-yet-installed ExecStart source.
    capture(['systemd-analyze', '--user', 'verify', candidate], evidence / 'service-check.log', env)
    if shutil.which('loginctl', path=env['PATH']):
        linger = subprocess.run(['loginctl', 'show-user', str(os.getuid()), '-p', 'Linger', '--value'],
                                capture_output=True, text=True)
        if linger.returncode or linger.stdout.strip() != 'yes':
            raise ValueError('Enable user lingering on the server before unattended operation: loginctl enable-linger')
    for name in manifest['files']:
        safe_path(root, name)
    backup = root / '.local/backups' / run; backup.mkdir(parents=True)
    old_unit = unit.read_bytes() if unit.exists() else None
    old_files = {}
    # Preserve any agent-written card on subsequent deployments, along with all live state/tools/wallets.
    names = [n for n in manifest['files'] if not (n == 'card.json' and (root / n).exists())]
    for name in names:
        path = root / name
        old_files[name] = path.exists()
        if path.exists():
            saved = backup / name; saved.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(path, saved)
    if old_unit is not None: (backup / 'previous.service').write_bytes(old_unit)
    (backup / 'files.json').write_text(json.dumps(old_files))
    print('Preflight passed. Stopping the old market service and switching to Round 4...', flush=True)
    try:
        for service in (OLD_UNIT, UNIT):
            if systemctl('show', service, '--property=LoadState', '--value', check=False).stdout.strip() == 'loaded':
                systemctl('stop', service)
                if systemctl('is-active', service, check=False).stdout.strip() in ('active', 'activating', 'deactivating'):
                    raise RuntimeError('Service did not stop: ' + service)
        for name in names:
            target = root / name; target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + '.deploy-tmp')
            if tmp.is_symlink(): raise ValueError('Refusing a symlinked temporary destination')
            shutil.copyfile(stage / name, tmp); tmp.replace(target)
        unit.parent.mkdir(parents=True, exist_ok=True); unit.write_text(config)
        systemctl('daemon-reload')
        log = root / 'logs/agent-kit.log'; offset = log.stat().st_size if log.exists() else 0
        systemctl('start', UNIT)
        name = json.loads((root / 'card.json').read_text())['name']
        deadline, notice = time.monotonic() + 300, 0
        while time.monotonic() < deadline:
            if ready(root, offset, name):
                systemctl('enable', UNIT)
                systemctl('disable', OLD_UNIT, check=False)
                print('READY: Round 4 shop registered and public Agent Card verified; service=' + UNIT, flush=True)
                print('This confirms registration, not successful purchases or settlements.', flush=True)
                return
            if time.monotonic() >= notice:
                print('Waiting for market registration, app startup and public card...', flush=True)
                notice = time.monotonic() + 30
            time.sleep(3)
        raise RuntimeError('Startup not verified within 300s; inspect logs/agent-kit.log and private .local/service-console.log')
    except BaseException:
        systemctl('stop', UNIT, check=False)
        for name, existed in old_files.items():
            if existed: shutil.copy2(backup / name, root / name)
            else: (root / name).unlink(missing_ok=True)
        if old_unit is None: unit.unlink(missing_ok=True)
        else: unit.write_bytes(old_unit)
        systemctl('daemon-reload', check=False)
        print('NOT READY: sources restored; trading services left stopped. Wallets, tools and logs preserved. '
              'Market registration/payments cannot be rolled back by a file restore.', flush=True)
        raise


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--sha256')
    parser.add_argument('--run')
    parser.add_argument('--app-link', action='store_true')
    args = parser.parse_args()
    if args.app_link:
        console = Path.home() / REMOTE / '.local/service-console.log'
        links = [line for line in console.read_text().splitlines() if line.startswith('[app] open https://')]
        if links: print(links[-1])  # User terminal only; caller must not save this as public evidence.
        return
    if not all((args.archive, args.sha256, args.run)):
        parser.error('--archive, --sha256 and --run are required')
    deploy(args.archive, args.sha256, args.run)


if __name__ == '__main__':
    main()
