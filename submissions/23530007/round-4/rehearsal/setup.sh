#!/usr/bin/env bash
# One-time setup of a rehearsal data folder; safe to run again (it only adds what is missing).
#   - agent-market/   the market's public source (Q00/agent-market, shallow clone)
#   - .venv/          Python with the market's requirements, pyarrow and huggingface_hub
#   - personas/       one Nemotron-Personas-Korea shard (about 220 MB, CC BY 4.0) and pool.jsonl (POOL_N adults, seed 7)
#   - admin.key       a random admin token for the local market (never printed)
# It also says whether the clone's kit still matches scripts/round4 (the kit the live agent runs).
#
#   ./setup.sh                          in REHEARSAL_HOME (default: ~/.local/share/r4-rehearsal; must be outside the repository)
#   POOL_N=40 ./setup.sh                personas in the pool (the live market samples 500)
#   UPDATE=1 ./setup.sh                 also pull the newest agent-market (do this before a real-LLM rehearsal)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
DATA=$(realpath -m "${REHEARSAL_HOME:-$HOME/.local/share/r4-rehearsal}")
WT=/home/yooms/ai-agent-engineering-101/.worktrees/round-4
case "$DATA/" in
  /home/yooms/ai-agent-engineering-101/*) echo "[setup] set REHEARSAL_HOME to a folder outside the repository"; exit 1 ;;
esac
mkdir -p "$DATA"
cd "$DATA"

if [ ! -d agent-market/.git ]; then
  gh repo clone Q00/agent-market agent-market -- --depth 1 2>/dev/null \
    || git clone --depth 1 https://github.com/Q00/agent-market agent-market
elif [ "${UPDATE:-0}" = 1 ]; then                        # a shallow clone of ours with no local edits: jump to the tip
  if git -C agent-market fetch -q --depth 1 origin main; then git -C agent-market reset -q --hard FETCH_HEAD
  else echo "[setup] could not fetch agent-market; keeping the old clone"; fi
fi
echo "[setup] agent-market at $(git -C agent-market log -1 --format='%h %cs %s' | cut -c1-90)"

if [ ! -x .venv/bin/python ]; then
  PYBIN=$(command -v python3.13 || command -v python3)
  "$PYBIN" -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r agent-market/requirements.txt pyarrow huggingface_hub
fi
echo "[setup] venv: $(.venv/bin/python --version)"

if [ ! -s personas/pool.jsonl ]; then
  mkdir -p personas
  if ! ls personas/data/train-*.parquet >/dev/null 2>&1; then
    .venv/bin/python -I -c "
import sys
from huggingface_hub import hf_hub_download
print(hf_hub_download('nvidia/Nemotron-Personas-Korea', 'data/train-00000-of-00009.parquet', repo_type='dataset',
                      local_dir=sys.argv[1]))" "$DATA/personas"
  fi
  .venv/bin/python -I agent-market/deploy/persona-pool.py personas/data personas/pool.jsonl "${POOL_N:-40}" 7
fi
echo "[setup] persona pool: $(wc -l < personas/pool.jsonl) personas"

[ -s admin.key ] || (umask 077; openssl rand -hex 24 > admin.key)
echo "[setup] admin token in $DATA/admin.key"

diffs=()
for f in agent_kit.py forge_runner.py market_kit.py maroo.py miniapp.py; do
  cmp -s "agent-market/publish/scripts/$f" "$WT/scripts/round4/$f" || diffs+=("$f")
done
if [ ${#diffs[@]} -eq 0 ]; then echo "[setup] the clone's kit matches scripts/round4"
else echo "[setup] NOTE: the clone's kit differs from scripts/round4 in: ${diffs[*]} (the market may have moved on)"; fi
