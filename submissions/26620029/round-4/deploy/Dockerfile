# Round 4 runtime only: Python 3.12, the kit's dependencies (pinned) and cloudflared. No code, key, claim code or LLM
# key is baked in; compose.yaml mounts them at run time.
# Python 3.12, not the Round 3 image's 3.14: coincurve has no 3.14 wheel and its source build fails there (2026-11-20).
FROM python:3.12-slim

ENV PIP_NO_CACHE_DIR=1 PYTHONUTF8=1 TZ=Asia/Seoul

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl tzdata \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.lock /tmp/requirements.lock
RUN pip install -r /tmp/requirements.lock

# the kit starts cloudflared itself for --tunnel and --app-tunnel (same release as the Round 3 image)
RUN curl -fsSL -o /usr/local/bin/cloudflared \
      https://github.com/cloudflare/cloudflared/releases/download/2026.10.1/cloudflared-linux-amd64 \
 && chmod +x /usr/local/bin/cloudflared

COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
