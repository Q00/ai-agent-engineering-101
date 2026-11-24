"""Check local Kit readiness and invoke the unmodified course entry point."""

import argparse
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile


ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
REPO_KIT = REPO / "scripts" / "round4" / "agent_kit.py"
KIT_COMMIT = "48195af332f3a4d35cc8b43782b993483a627bb0"
CACHE_KIT = ROOT / ".runtime" / KIT_COMMIT / "agent_kit.py"
KIT_FILES = ("agent_kit.py", "forge_runner.py", "maroo.py", "market_kit.py", "miniapp.py")
MARKET = "https://market.ourolabs.ai"
MODULES = ("a2a", "uvicorn", "httpx", "eth_account", "coincurve")


def kit_path():
    return CACHE_KIT if all((CACHE_KIT.parent / part).is_file() for part in KIT_FILES) else REPO_KIT


def prepare_kit():
    """Copy official Git objects into an ignored cache; preserve course files."""
    names = [f"scripts/round4/{part}" for part in KIT_FILES]
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={REPO.as_posix()}", "archive", KIT_COMMIT, "--", *names],
        cwd=REPO, check=True, capture_output=True, timeout=20,
    )
    with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as archive:
        contents = {part: archive.extractfile(name).read() for part, name in zip(KIT_FILES, names)}
    CACHE_KIT.parent.mkdir(parents=True, exist_ok=True)
    for part, data in contents.items():
        target = CACHE_KIT.parent / part
        scratch = target.with_suffix(".tmp")
        scratch.write_bytes(data)
        scratch.replace(target)
    return CACHE_KIT


def cloudflared_path():
    on_path = shutil.which("cloudflared")
    if on_path:
        return Path(on_path).resolve()
    for candidate in (
        ROOT / ".runtime" / "cloudflared.exe",
        REPO / ".venv" / "Scripts" / "cloudflared.exe",
    ):
        if candidate.is_file():
            return candidate
    return None


def preflight(kit, public_url=None, app_tunnel=False):
    problems = []
    if sys.version_info < (3, 10):
        problems.append("Python 3.10+ is required")
    if not kit.is_file():
        problems.append("official scripts/round4/agent_kit.py is missing")
    try:
        config = json.loads((ROOT / "agent.json").read_text(encoding="utf-8"))["llm"]
    except (OSError, ValueError, KeyError):
        problems.append("agent.json has no readable llm configuration")
        return problems
    for module in MODULES:
        if importlib.util.find_spec(module) is None:
            problems.append(f"missing Python module: {module}")
    if (not public_url or app_tunnel) and cloudflared_path() is None:
        problems.append("cloudflared is unavailable")
    base = (os.environ.get("AGENT_LLM_BASE") or config.get("base") or "").rstrip("/")
    if base in ("market", f"{MARKET}/llm/v1"):
        if kit.is_file() and "/llm/v1" not in kit.read_text(encoding="utf-8"):
            problems.append("market model desk requires the official v5.1 kit; use --prepare-kit")
    else:
        model = (os.environ.get("AGENT_LLM_MODEL") or config.get("model") or "").strip()
        if not model or model.startswith("<"):
            problems.append("AGENT_LLM_MODEL is unset")
        if not any(os.environ.get(name, "").strip() for name in
                   ("AGENT_LLM_KEY", "OPENROUTER_API_KEY", config.get("key_env", ""))):
            problems.append("LLM key environment variable is unset")
    if not os.environ.get("MARKET_OWNER", "").strip():
        problems.append("MARKET_OWNER is unset")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="launch and join the live Round 4 market")
    parser.add_argument("--prepare-kit", action="store_true", help="cache the official pinned Kit from local Git")
    parser.add_argument("--name", default="26510121-shop")
    parser.add_argument("--app-port", type=int, default=8800)
    parser.add_argument("--app-tunnel", action="store_true")
    parser.add_argument("--public-url", help="reuse an existing HTTPS endpoint")
    parser.add_argument("--agent-port", type=int)
    args = parser.parse_args()
    if not 1 <= args.app_port <= 65535 or (args.agent_port is not None and (
        not 1 <= args.agent_port <= 65535 or args.agent_port == args.app_port
    )):
        parser.error("ports must be distinct and between 1 and 65535")
    if args.public_url and not (args.public_url.startswith("https://") and args.agent_port):
        parser.error("--public-url requires HTTPS and --agent-port for the existing forwarder")
    kit = kit_path()
    if args.prepare_kit:
        try:
            kit = prepare_kit()
        except (OSError, subprocess.SubprocessError, KeyError, tarfile.TarError):
            print(f"[preflight] official kit commit {KIT_COMMIT} is unavailable or could not be copied")
            return 1
        print(f"[preflight] cached official kit commit {KIT_COMMIT}")
        if not args.run:
            return 0
    issues = preflight(kit, args.public_url, args.app_tunnel)
    if issues:
        for issue in issues:
            print(f"[preflight] {issue}")
        return 1
    if not args.run:
        print("[preflight] local launch prerequisites present")
        return 0
    command = [sys.executable, str(kit), "run", "--dir", str(ROOT), "--market", MARKET,
               "--name", args.name, "--app", str(args.app_port)]
    if 'KIT_VERSION = "v5"' in kit.read_text(encoding="utf-8"):
        command.append("--shop-only")
    command.extend(["--public-url", args.public_url] if args.public_url else ["--tunnel"])
    if args.agent_port:
        command.extend(["--port", str(args.agent_port)])
    if args.app_tunnel:
        command.append("--app-tunnel")
    environment = os.environ.copy()
    cloudflared = cloudflared_path()
    if cloudflared:
        environment["PATH"] = str(cloudflared.parent) + os.pathsep + environment.get("PATH", "")
    try:
        return subprocess.run(command, cwd=REPO, env=environment).returncode
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
