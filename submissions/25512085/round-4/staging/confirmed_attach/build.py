"""Offline release gate. No candidate is emitted from the unmodified v90 contract."""
import hashlib
from pathlib import Path
import subprocess
import sys


REPO = Path(__file__).resolve().parents[5]
PREFIX = "submissions/25512085/round-4"
BASE = "df87e54500b6ec4529d67171e263562eeb8f42f1"
KIT = "kit/agent_kit.py"
RUNNER = "kit/forge_runner.py"
LOGIC = "tools/sales_handler/logic.py"
SOURCES = {
    KIT: "e1d1fa8935b983da1b9a83ecac54bb1154b6278e1a6e3127f415d61b2c4a38db",
    RUNNER: "47b1ef002da564b60596a8913f8efd733ce696dd04e2743776be52e28df59064",
    LOGIC: "819c0abe74debbda6067b048e9f9ef361e347c9dacf5672136f958ef11484280",
}

BLOCKERS = (
    "The runner's confirmed_turn attests only pending task, claimed buyer, and text; "
    "it is not authenticated purchase consent.",
    "A2A history is keyed by task ID and holds free-form text/data, not typed terms "
    "issued to an authenticated buyer and accepted on the current message.",
    "v90 accepts an absent price or a match at the alternate price; it can sign "
    "different terms and can sign the same task again.",
    "The kit checks pending status before invoking the runner and before retaining "
    "an attachment, but its signer does not recheck at signing time.",
)

DESIGN = (
    "Keep normal natural-language shopping; resolve ambiguous replies with a "
    "customer-visible confirmation action bound to a server-owned offer, not a "
    "keyword list, caller-supplied DataPart, or model assertion.",
    "Bind that one-time acceptance to authenticated buyer/session, task/context, "
    "current event/message, and the latest exact SKU/grade/quantity/price. "
    "At the signer, atomically verify liveness, exact current terms, reservation, "
    "and idempotency before allowing a signature.",
    "Publish one attachment from that committed issuance to the bound reply, "
    "with an idempotent delivery identity. Do not re-sign to retry delivery.",
)


def read_sources():
    """Read exact Git blobs, independent of working tree files and checkout filters."""
    sources = {}
    for path, expected in SOURCES.items():
        raw = subprocess.check_output(
            ["git", "cat-file", "blob", f"{BASE}:{PREFIX}/{path}"], cwd=REPO
        )
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch: {path}")
        sources[path] = raw
    return sources


def main():
    try:
        sources = read_sources()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f"BLOCKED: cannot verify the pinned baseline: {exc}", file=sys.stderr)
        return 2
    print(f"BLOCKED: no confirmed-attachment candidate emitted from {BASE}", file=sys.stderr)
    for path in sources:
        print(f"  verified {SOURCES[path]}  {path}", file=sys.stderr)
    for reason in BLOCKERS:
        print(f"  - {reason}", file=sys.stderr)
    for step in DESIGN:
        print(f"  > {step}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
