#!/usr/bin/env python3
"""Mac entrypoint: package, one SSH login, staged install and service startup.

--prepare-only makes a public-source archive without contacting the server.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import tarfile
import tempfile

from local_support import ROOT, run_id, verify_vendor
from deploy.install_server import REMOTE, allowed_source


def prepare(root=ROOT):
    run = run_id('deploy-round4')
    candidates = [*root.iterdir()]
    for folder in ('app', 'strategy', 'vendor', 'tests', 'deploy'):
        if (root / folder).is_dir(): candidates.extend((root / folder).iterdir())
    files = [p for p in candidates if allowed_source(p.relative_to(root).as_posix())]
    for path in files:
        if not path.is_file(): raise ValueError('Expected a regular source file')
        for parent in (path, *path.parents):
            if parent == root.parent: break
            if parent.is_symlink(): raise ValueError('Symlinks may not be packaged')
    manifest = {'run': run, 'files': {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                                    for p in sorted(files)}}
    out = root / '.local' / run
    out.mkdir(parents=True, mode=0o700)
    archive = out / 'source.tar.gz'
    with tarfile.open(archive, 'w:gz') as bundle:
        for path in sorted(files):
            bundle.add(path, arcname=path.relative_to(root).as_posix(), recursive=False)
        raw = json.dumps(manifest, indent=2).encode()
        info = tarfile.TarInfo('release-manifest.json'); info.size = len(raw); info.mode = 0o600
        bundle.addfile(info, io.BytesIO(raw))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    evidence = root / 'logs' / run
    evidence.mkdir(parents=True)
    (evidence / 'package-manifest.json').write_text(json.dumps(dict(manifest, archive_sha256=digest), indent=2) + '\n')
    print(f'Prepared {len(files)} public source files. Private files, wallets, logs and generated tools excluded.', flush=True)
    return run, archive, digest, evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    verify_vendor()
    if not args.prepare_only:
        print('Checking local source before SSH deployment...', flush=True)
        subprocess.run([str(ROOT / '.venv/bin/python'), str(ROOT / 'run_checks.py')], check=True)
    run, archive, digest, evidence = prepare()
    if args.prepare_only:
        print('Archive:', archive)
        return 0
    host = 'daintI'
    with tempfile.TemporaryDirectory(prefix='round4-ssh-') as tmp:
        socket = str(Path(tmp) / 'control')
        ssh = ['ssh', '-S', socket, '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', host]
        connected = False
        try:
            print('SSH 비밀번호가 필요하면 터미널에 입력하세요. 비밀번호는 저장하지 않습니다.', flush=True)
            subprocess.run(['ssh', '-M', '-S', socket, '-o', 'ControlPersist=600', '-o', 'ConnectTimeout=10',
                            '-o', 'NumberOfPasswordPrompts=1', '-fN', host], check=True)
            connected = True
            incoming = f'{REMOTE}/.local/incoming/{run}'
            subprocess.run(ssh + ['umask 077; mkdir -p ' + shlex.quote(incoming)], check=True)
            subprocess.run(['scp', '-o', 'ControlPath=' + socket, '-o', 'BatchMode=yes', str(archive),
                            str(ROOT / 'deploy/install_server.py'), host + ':' + incoming + '/'], check=True)
            command = shlex.join(['python3', incoming + '/install_server.py', '--archive', incoming + '/source.tar.gz',
                                  '--sha256', digest, '--run', run])
            with (evidence / 'server-deployment.log').open('x') as log:
                process = subprocess.Popen(ssh + [command], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                           text=True, bufsize=1)
                for line in process.stdout:
                    print(line, end='', flush=True); log.write(line); log.flush()
                code = process.wait()
                log.write(f'SSH/INSTALL EXIT: {code}\n')
            if code:
                # Startup output may contain the private app link: keep it outside public evidence.
                diagnostic = archive.parent / 'server-console.log'
                try:
                    with diagnostic.open('xb') as stream:
                        os.chmod(diagnostic, 0o600)
                        fetched = subprocess.run(ssh + ['cat ' + shlex.quote(REMOTE + '/.local/service-console.log')],
                                                 stdout=stream, stderr=subprocess.DEVNULL, timeout=20)
                    if fetched.returncode == 0:
                        print('서버 실행 로그를 비공개 폴더에 보존했습니다:', diagnostic)
                except (OSError, subprocess.TimeoutExpired):
                    print('서버 실행 로그 자동 수집 실패; 원래 배포 오류는 아래 로그에 보존됩니다.')
                print('배포 완료를 확인하지 못했습니다. 원본 로그:', evidence)
                return code
            # The app access URL is private: show it only on the user's terminal, never in deployment evidence.
            subprocess.run(ssh + [shlex.join(['python3', REMOTE + '/deploy/install_server.py', '--app-link'])], check=True)
            return 0
        except KeyboardInterrupt:
            print('중단됐습니다. 재실행 전 서버 round4-market.service 상태를 확인하세요.')
            return 130
        except (OSError, subprocess.CalledProcessError) as exc:
            print(f'SSH/전송 실패: {type(exc).__name__}. 서버 시작 완료로 판단하지 않습니다.')
            return 1
        finally:
            if connected:
                subprocess.run(['ssh', '-S', socket, '-O', 'exit', host], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, check=False)


if __name__ == '__main__':
    raise SystemExit(main())
