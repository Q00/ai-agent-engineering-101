FROM cloudflare/cloudflared:2026.10.1 AS tunnel
FROM python:3.12.11-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TZ=UTC
WORKDIR /opt/r4
COPY --from=tunnel /usr/local/bin/cloudflared /usr/local/bin/cloudflared
COPY kit/ ./kit/
COPY run_kit.py kit_entry.py opening_prompt.py opening_compact.py deep_review.py send_owner.py opening-order.json opening-reference.json preforge_r4.py llm_relay.py llm_transport.py llm_failover.py budget-policy.json ./
RUN python -m pip install --no-cache-dir 'a2a-sdk[http-server]==1.2.2' \
    'uvicorn==0.54.0' 'httpx==0.28.1' 'eth-account==0.14.0' 'coincurve==21.0.0' \
    && useradd --uid 10001 --create-home r4kit \
    && cloudflared --version \
    && python -I /opt/r4/kit/agent_kit.py starter --dir /tmp/r4-smoke --app \
    && test -s /tmp/r4-smoke/app/index.html \
    && rm -rf /tmp/r4-smoke

COPY docs/forge_specs/ ./forge_specs/
COPY docs/R4_개장첫시간_확인표.md ./operator/
COPY seed/ ./seed/
COPY release-manifest.json ./release-manifest.json
RUN chmod -R a+rX /opt/r4/forge_specs /opt/r4/operator /opt/r4/seed \
    && chmod a+r /opt/r4/release-manifest.json /opt/r4/budget-policy.json /opt/r4/opening-order.json /opt/r4/opening-reference.json

ENTRYPOINT ["python", "-IB", "/opt/r4/run_kit.py"]
