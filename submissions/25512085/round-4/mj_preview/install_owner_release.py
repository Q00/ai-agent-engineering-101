"""VM-only one-time deployment. Refuses existing destinations and divergent live HTML.

Run from a new private staging folder with a verified manifest, not from the app or as root.
Changes only new owner resources and one navigation link. On failure preserve state for audit.
"""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import pwd
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import urllib.error
import urllib.request


ROOT = Path("/home/comalswjd/round4-work/submissions/25512085/round-4")
STAGE = Path(__file__).resolve().parent
PRIV = ROOT/".kit/mj_owner_service"
RELEASE = PRIV/"release"
PUBLIC = ROOT/"app/mj-observation"
INDEX = ROOT/"app/index.html"
NAME = "onjongil-mj-observer.service"
UNIT = Path("/etc/systemd/system")/NAME
LINK = '      <a class="btn" href="/mj-observation/index.html">점주 보조조회</a>'.encode()
FILES = {NAME, "MJ-market-observer.py", "owner_worker.py", "observation.py", "view.js", "index.html",
         "install_owner_release.py"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def command(argv, *, data=None, timeout=25):
    result = subprocess.run(argv, input=data, capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"command failed ({Path(argv[0]).name}, rc={result.returncode})")
    return result.stdout.decode().strip()


def ctl(*args):
    return command(["sudo", "-n", "/usr/bin/systemctl", *args])


def prop(k):
    return command(["/usr/bin/systemctl", "show", NAME, "--property="+k, "--value"])


def anonymous():
    states = []
    for url in ("/", "/live_market.json", "/mj-observation/index.html",
                "/mj-observation/view.js", "/mj-observation/snapshot.json"):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8800"+url, timeout=4) as r:
                states.append(r.status)
        except urllib.error.HTTPError as e:
            states.append(e.code)
    check(states == [401]*5, "active listener is not the expected Gate")
    return states


def agent_matches(pid, start):
    p = Path("/proc")/str(pid)
    args = (p/"cmdline").read_bytes().split(b"\0")
    return ((p/"stat").read_text().rsplit(") ", 1)[1].split()[19] == start
            and (p/"cwd").resolve() == ROOT.parents[2]
            and any(x.endswith(b"/agent_kit.py") for x in args) and b"run" in args
            and b"--app-tunnel" in args and b"submissions/25512085/round-4" in args)


def index_replace(content, old_hash, mode):
    # Prepare privately on the same filesystem. Do not publish a backup in the app directory.
    with tempfile.NamedTemporaryFile(dir=STAGE, delete=False) as f:
        p = Path(f.name)
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    p.chmod(mode)
    check(not INDEX.is_symlink() and sha(INDEX.read_bytes()) == old_hash, "live index changed, refusing replace")
    os.replace(p, INDEX)


async def same_gate():
    """Use actual deployed static files/kit, but a fresh independent test key, not the owner's credential."""
    import httpx
    sys.path.insert(0, str(ROOT.parents[2]/"scripts/round4"))
    import miniapp
    with tempfile.TemporaryDirectory(dir=STAGE) as tmp:
        folder = Path(tmp)
        (folder/"app").symlink_to(ROOT/"app", target_is_directory=True)
        key = secrets.token_urlsafe(20)
        gate = miniapp.app(folder, SimpleNamespace(app_tools={}), SimpleNamespace(tools={}), None, key=key)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=gate),
                                     base_url="http://owner-check") as c:
            page = "/mj-observation/index.html"
            check((await c.get(page)).status_code == 401, "test Gate did not deny anonymous user")
            c.cookies.set(miniapp.COOKIE, key)
            home, view, script, data = [await c.get(x) for x in ("/", page, "/mj-observation/view.js",
                                                                  "/mj-observation/snapshot.json")]
            check(all(x.status_code == 200 for x in (home, view, script, data)), "test Gate not serving release")
            check(home.content.count(LINK) == 1 and "점주 보조조회" in view.text, "menu or page missing")
            check(sha(script.content) == sha((STAGE/"view.js").read_bytes()), "static JS mismatch")
            return data.json()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest-sha", required=True)
    ap.add_argument("--index-sha", required=True)
    ap.add_argument("--agent-pid", type=int, required=True)
    args = ap.parse_args()
    os.umask(0o077)
    check(os.getuid() != 0 and pwd.getpwuid(os.getuid()).pw_name == "comalswjd", "unexpected deploy user")
    check(STAGE.parent == ROOT/".deploy" and STAGE.name.startswith("owner-ro-"), "unexpected staging directory")
    manifest = (STAGE/"manifest.json").read_bytes()
    check(sha(manifest) == args.manifest_sha, "manifest digest mismatch")
    hashes = json.loads(manifest)
    check(set(hashes) == FILES, "unexpected staging manifest")
    for n, digest in hashes.items():
        file = STAGE/n
        check(not file.is_symlink() and file.is_file() and digest == sha(file.read_bytes()), "staged file mismatch")
    before = INDEX.read_bytes()
    check(INDEX.resolve() == INDEX and sha(before) == args.index_sha, "unexpected live index")
    anchor = next((l for l in before.splitlines(keepends=True) if b'id="polBtn"' in l and b"</button>" in l), None)
    check(anchor and anchor.endswith(b"\n") and before.count(b'id="polBtn"') == 1 and
          b"/mj-observation/index.html" not in before, "index cannot receive this release")
    new = before.replace(anchor, anchor+LINK+(b"\r\n" if anchor.endswith(b"\r\n") else b"\n"), 1)
    mode = stat.S_IMODE(INDEX.stat().st_mode)
    start = (Path("/proc")/str(args.agent_pid)/"stat").read_text().rsplit(") ", 1)[1].split()[19]
    check(agent_matches(args.agent_pid, start), "unexpected shop process")
    check(all(not p.exists() and not p.is_symlink() for p in (PRIV, PUBLIC, UNIT)), "destination already exists")
    check(prop("LoadState") == "not-found", "existing unit not owned by this deployment")
    anonymous()
    with (STAGE/"index.before.html").open("xb") as out:
        out.write(before)
    check(sha((STAGE/"index.before.html").read_bytes()) == args.index_sha, "backup mismatch")
    print("Preflight OK. Private live index backup SHA256", args.index_sha, flush=True)
    installed = exposed = made_private = made_public = False
    try:
        PRIV.mkdir(mode=0o700)
        made_private = True
        RELEASE.mkdir(mode=0o700)
        PUBLIC.mkdir(mode=0o700)
        made_public = True
        for n in ("owner_worker.py", "observation.py", "MJ-market-observer.py"):
            shutil.copyfile(STAGE/n, RELEASE/n)
        for n in ("index.html", "view.js"):
            shutil.copyfile(STAGE/n, PUBLIC/n)
        # Verify unit syntax, then create a new *root-owned copy*: no privileged service symlink
        # to a user-writable unit file. No change to login/linger, sudoers or other services.
        command(["/usr/bin/systemd-analyze", "verify", str(STAGE/NAME)])
        put_unit = ("import os,sys,hashlib; from pathlib import Path; d=sys.stdin.buffer.read(16385); "
                    "assert len(d)<16385 and hashlib.sha256(d).hexdigest()==sys.argv[1]; "
                    "fd=os.open('/etc/systemd/system/onjongil-mj-observer.service',"
                    "os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644); "
                    "f=os.fdopen(fd,'wb'); f.write(d); f.flush(); os.fsync(f.fileno()); f.close()")
        command(["sudo", "-n", "/usr/bin/python3", "-I", "-B", "-S", "-c", put_unit, hashes[NAME]],
                data=(STAGE/NAME).read_bytes())
        installed = True
        ctl("daemon-reload")
        ctl("start", NAME)
        first_pid = prop("MainPID")
        check(first_pid.isdigit() and int(first_pid) > 1, "new service did not start")
        print("New observer PID", first_pid, "running; waiting for its verified ledger checkpoint.", flush=True)
        stop = time.monotonic()+170
        first_stamp = None
        while time.monotonic() < stop:
            check(prop("ActiveState") == "active" and prop("MainPID") == first_pid, "new observer did not stay active")
            try:
                data = json.loads((PUBLIC/"snapshot.json").read_bytes())
            except FileNotFoundError:
                data = {}
            if data:
                first_stamp = first_stamp if first_stamp is not None else data["as_of"]
                if (data["as_of"] != first_stamp and data.get("database") == "read_only"
                        and all(data.get(k, {}).get("state") == "fresh" for k in ("restock", "shops", "ledger"))
                        and all(0 <= time.time()-data[k]["observed_at"] < 120 for k in ("restock","shops","ledger"))):
                    break
            time.sleep(2)
        else:
            raise RuntimeError("did not get two publications and a fresh complete ledger")
        check(agent_matches(args.agent_pid, start), "shop process changed independently")
        anonymous()
        index_replace(new, args.index_sha, mode)
        exposed = True
        data = asyncio.run(same_gate())
        check(all(data[k]["state"] == "fresh" for k in ("shops","restock","ledger")), "serving old data")
        ctl("enable", NAME)
        check(command(["/usr/bin/systemctl","is-enabled",NAME]) == "enabled", "observer not enabled")
        check(agent_matches(args.agent_pid, start), "shop process changed")
        audit = {"time":time.time(), "observer_pid":int(first_pid), "shop_pid_unchanged":args.agent_pid,
                 "unit_enabled":True, "observer_restarts":int(prop("NRestarts")),
                 "production_unauthenticated":anonymous(), "same_vm_test_owner_home_page_js_data":[200]*4,
                 "live_index_original":args.index_sha, "live_index_now":sha(new),
                 "latest":data, "deployed_files":hashes}
        with (STAGE/"verification.json").open("x", encoding="utf-8") as f:
            json.dump(audit, f, ensure_ascii=False, indent=2)
        print("VERIFIED", json.dumps(audit, ensure_ascii=True), flush=True)
    except BaseException:
        if exposed:
            index_replace(before, sha(new), mode)
            print("Restored original index; archive retained.", flush=True)
        if installed:
            # Touch only the service created by this invocation.
            ctl("stop", NAME)
            ctl("disable", NAME)
            remove_ours = ("import hashlib,sys; from pathlib import Path; "
                           "p=Path('/etc/systemd/system/onjongil-mj-observer.service'); "
                           "assert not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==sys.argv[1]; "
                           "p.unlink()")
            command(["sudo", "-n", "/usr/bin/python3", "-I", "-B", "-S", "-c", remove_ours, hashes[NAME]])
            ctl("daemon-reload")
        if made_public:
            PUBLIC.rename(STAGE/"not-activated-page")
        if made_private:
            PRIV.rename(STAGE/"not-activated-store")
        raise


if __name__ == "__main__":
    main()
