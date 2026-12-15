#!/usr/bin/env bash
# Round 4 (kit v5.1, shop only by default): one agent "ggari0703" with its mini app. Opens Tue 11/24 19:00 KST.
#   bash round4-run.sh --setup    install the Round 4 dependencies into the venv (once)
#   bash round4-run.sh --check    show what is missing, change nothing
#   bash round4-run.sh --desk     run on the market's model desk (no OpenAI key; AGENT_LLM_BASE=market)
#   bash round4-run.sh            run the agent + mini app (phone link via --app-tunnel); Ctrl-C stops it
# Needs in the environment: OPENAI_API_KEY (agent.json's key_env). The claim code comes from MARKET_OWNER, or from
# supervise.sh as in Round 3. Keys never go into files under submissions/.
set -u -o pipefail
ROOT='/Users/simgyuseong/AXtransformation/agent-market'
REPO='/Users/simgyuseong/AXtransformation/ai-agent-engineering-101'
DIR="$REPO/submissions/25512087/round-4"
PY="$ROOT/.venv/bin/python"
export PATH="$ROOT/.venv/bin:$ROOT/bin:$PATH"
NAME=ggari0703

if [ "${1:-}" = "--setup" ]; then
  "$PY" -m pip install -q "a2a-sdk[http-server]" uvicorn httpx eth-account coincurve certifi && echo "deps ok"
  command -v cloudflared >/dev/null || echo "!! cloudflared not found: brew install cloudflared"
  exit 0
fi

if [ "${1:-}" = "--desk" ]; then export AGENT_LLM_BASE=market; shift; fi
OWNER="${MARKET_OWNER:-$(sed -n 's/.*MARKET_OWNER:-\([^}]*\)}.*/\1/p' "$ROOT/supervise.sh" | head -1)}"
missing=0
"$PY" -c "import a2a, uvicorn, httpx, eth_account, coincurve" 2>/dev/null || { echo "!! deps missing: bash $0 --setup"; missing=1; }
command -v cloudflared >/dev/null || { echo "!! cloudflared missing: brew install cloudflared"; missing=1; }
[ "${AGENT_LLM_BASE:-}" = market ] || [ -n "${OPENAI_API_KEY:-}" ] || { echo "!! export OPENAI_API_KEY=... (environment only, never in a file)"; missing=1; }
[ -n "$OWNER" ] || { echo "!! export MARKET_OWNER=<claim code from https://market.ourolabs.ai/join>"; missing=1; }
grep -q '<model id>' "$DIR/agent.json" && { echo "!! agent.json llm.model is still <model id>"; missing=1; }
if [ "${1:-}" = "--check" ]; then [ $missing = 0 ] && echo "ready"; exit $missing; fi
[ $missing = 0 ] || exit 1

# python.org Python on macOS has no CA bundle for urllib (model calls): use certifi's
export SSL_CERT_FILE="${SSL_CERT_FILE:-$("$PY" -c 'import certifi; print(certifi.where())' 2>/dev/null)}"
[ -n "$SSL_CERT_FILE" ] || echo "!! certifi missing: bash $0 --setup"
cd "$REPO"
nohup caffeinate -dims -w $$ >/dev/null 2>&1 &
exec "$PY" scripts/round4/agent_kit.py run --dir "$DIR" --market https://market.ourolabs.ai \
     --name "$NAME" --owner "$OWNER" --tunnel --app 8800 --app-tunnel
