#!/bin/bash
# Kiro Select: the people's side of the VM (run as root: sudo bash setup_vm.sh /tmp/kiro-ops).
# Accounts: expert (holds the OpenAI key, runs the expert server), kirowatch (reads the agent's folder for checks).
# The kit itself runs as agent (made on 11/27). Nothing here prints a key or a token.
# Safe to run again: it keeps the token, the key, the env file and the expert server's state.
set -euo pipefail
SRC=${1:?usage: setup_vm.sh <folder with the ops files>}
AGENT_HOME=/home/agent/round4

# --- accounts
id expert >/dev/null 2>&1 || useradd --system --create-home --home-dir /home/expert --shell /usr/sbin/nologin expert
id kirowatch >/dev/null 2>&1 || useradd --system --no-create-home --home-dir /var/lib/kiro --shell /usr/sbin/nologin kirowatch
usermod -aG agent kirowatch                      # reads the agent's folder (group r-x); never writes it
chmod 700 /home/expert
install -d -o expert -g expert -m 700 /home/expert/secrets /home/expert/state /home/expert/logs

# --- programs (root's, read-only to everyone else)
install -d -m 755 /opt/kiro
install -m 755 "$SRC/expert_server.py" "$SRC/kiro_ops.py" /opt/kiro/
install -m 755 "$SRC/kiro-set-secret" /usr/local/sbin/kiro-set-secret

# --- the expert server's config and playbook (the config is replaced; the state is kept)
install -o expert -g expert -m 640 "$SRC/expert.json" /home/expert/expert.json
install -o expert -g expert -m 640 "$SRC/playbook.md" /home/expert/playbook.md
[ -f /home/expert/state/phase ] || { echo first > /home/expert/state/phase; chown expert:expert /home/expert/state/phase; }

# --- the main token: one copy for the server, one for the kit's environment (root only)
install -d -m 700 /etc/kiro
if [ ! -s /home/expert/secrets/main.token ]; then
  umask 077
  TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
  printf '%s\n' "$TOKEN" > /home/expert/secrets/main.token
  chown expert:expert /home/expert/secrets/main.token; chmod 600 /home/expert/secrets/main.token
  touch /etc/kiro/kit.env; chmod 600 /etc/kiro/kit.env
  grep -v '^KIRO_EXPERT_TOKEN=' /etc/kiro/kit.env > /etc/kiro/kit.env.new || true
  printf 'KIRO_EXPERT_TOKEN=%s\n' "$TOKEN" >> /etc/kiro/kit.env.new
  install -m 600 /etc/kiro/kit.env.new /etc/kiro/kit.env; rm -f /etc/kiro/kit.env.new
  unset TOKEN
fi
[ -f /home/expert/secrets/openai.key ] || install -o expert -g expert -m 600 /dev/null /home/expert/secrets/openai.key

# --- places for reports, rotated logs, old agent.json files, and the kit's printed output (root only: the app link)
install -d -o root -g kirowatch -m 755 /var/lib/kiro
install -d -o kirowatch -g kirowatch -m 755 /var/lib/kiro/reports /var/lib/kiro/log-archive /var/lib/kiro/board
install -d -o root -g root -m 700 /var/lib/kiro/agent-json
install -d -o root -g root -m 700 /var/log/kiro
[ -f /var/log/kiro/kit-stdout.log ] || install -o root -g root -m 600 /dev/null /var/log/kiro/kit-stdout.log

# --- services
install -m 644 "$SRC"/systemd/*.service "$SRC"/systemd/*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now kiro-expert.service kiro-watchdog.timer kiro-check.timer kiro-archive.timer kiro-board.timer kiro-inbox.timer kiro-supply.timer
# kiro-kit.service is installed but not enabled or started: opening the shop is its own step.

echo "== check"
systemctl is-active kiro-expert.service kiro-watchdog.timer kiro-check.timer kiro-archive.timer kiro-board.timer kiro-inbox.timer kiro-supply.timer
systemctl is-enabled kiro-kit.service || true
sleep 1
curl -s http://127.0.0.1:9100/health | python3 -c 'import json,sys; h=json.load(sys.stdin); print({k: h[k] for k in ("phase", "cap_usd", "spent_usd", "key_present")})'
ls -ld /home/expert /home/expert/secrets /etc/kiro /var/log/kiro /var/lib/kiro/*
