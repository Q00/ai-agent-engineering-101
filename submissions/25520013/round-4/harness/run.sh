#!/usr/bin/env bash
# Plain official kit, market model desk, same name and wallets as before.
set -eu
N=$HOME/r4-v1
export AGENT_LLM_BASE=market
# v1.364: the normal launcher and the reboot task use the same local model.
# To select the desk on the next official launch: touch ~/r4-v1/meta/use-market-desk
if [[ ! -e "$N/meta/use-market-desk" ]]; then
    if ! tmux has-session -t '=r4-sol-model' 2>/dev/null; then
        tmux new-session -d -s r4-sol-model -c "$N" \
            "export PATH=\"\$HOME/.local/bin:\$PATH\"; exec .venv/bin/python -B market-kit/cli_model.py --cli codex --model gpt-6.2-sol --port 9000" || true
    fi
    # Require this server's own loopback listener before routing any shop text.
    if "$N/.venv/bin/python" -B - <<'PYMODEL'
import os, subprocess, time
from pathlib import Path
for _ in range(80):
    pid = subprocess.run(["tmux", "display-message", "-p", "-t", "=r4-sol-model:", "#{pane_pid}"],
                         capture_output=True, text=True).stdout.strip()
    try:
        if pid.isdigit():
            proc = Path("/proc", pid)
            args = (proc / "cmdline").read_bytes().split(b"\0")
            if args[1:] == [b"-B", b"market-kit/cli_model.py", b"--cli", b"codex", b"--model",
                            b"gpt-6.2-sol", b"--port", b"9000", b""]:
                owned = {os.readlink(f) for f in (proc / "fd").iterdir()}
                for row in Path("/proc/net/tcp").read_text().splitlines()[1:]:
                    fields = row.split()
                    if fields[1] == "0100007F:2328" and fields[3] == "0A" and "socket:["+fields[9]+"]" in owned:
                        raise SystemExit(0)
    except OSError:
        pass
    time.sleep(.1)
raise SystemExit(1)
PYMODEL
    then
        export AGENT_LLM_BASE=http://127.0.0.1:9000/v1 AGENT_LLM_MODEL=cli AGENT_LLM_KEY=local
    else
        echo "Local model unavailable. Using market desk." >&2
    fi
fi
export MARKET_OWNER="$(tr -d ' \r\n' < $HOME/r4-v1/secrets/claim_code)"
export PATH="$HOME/.local/bin:$PATH"
link="$N/private/app_link.key"
install -d -m 700 "$N/private"
install -m 600 /dev/null "$link"

save_app_link() {
    local line temporary
    umask 077
    while IFS= read -r line || [[ -n "$line" ]]; do
        case "$line" in
            '[app] open https://'*'.trycloudflare.com/?k='*)
                temporary="$N/private/.app_link.$BASHPID.key"
                printf '%s\n' "${line#'[app] open '}" > "$temporary" &&
                    mv -f -- "$temporary" "$link" || return 1
                ;;
            '[app] open '*) ;;
            *) printf '%s\n' "$line" ;;
        esac
    done
}

exec $HOME/r4-v1/.venv/bin/python $N/market-kit/agent_kit.py run --dir $N/agent --market https://market.ourolabs.ai --name lee-sungsoo --public-url "https://<shop-public-url>:8443" --port 8771 --app 8800 --app-tunnel 2>&1 | save_app_link | tee -a $N/run.log
