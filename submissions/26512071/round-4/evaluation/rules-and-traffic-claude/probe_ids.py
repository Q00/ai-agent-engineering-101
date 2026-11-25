"""Exact own-probe task IDs (server task UUIDs) mapped to ops-memory scopes; no text-global exclusion."""
import glob, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
PROBE_FILES = [
    'evaluation/public-recovery-claude/LIVE_FINDINGS.json',
    'evaluation/public-recovery-claude/purchase-diagnostic-results.json',
    'evaluation/public-recovery-claude/op-0*-response.json',
    'evaluation/sales-readiness/kimchi-after-rootfix-*/public-probes*.json',
    'evaluation/ai-led-design-claude/live-probe.json',
    'evaluation/ai-led-design-claude/live-probe-47040-fallback.json',
    'evaluation/ai-led-design-claude/live-probe-parent.json',
    'evaluation/ai-led-design-claude/parent-natural-customer-probes.json',
    'evaluation/rules-and-traffic-claude/final-probe*.json',
]
def probe_task_ids():
    out = {}
    for pattern in PROBE_FILES:
        for f in sorted(glob.glob(str(ROOT/pattern))):
            for u in UUID.findall(open(f, encoding='utf-8', errors='ignore').read()):
                out.setdefault(u, Path(f).relative_to(ROOT).as_posix())
    return out
