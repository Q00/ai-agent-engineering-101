"""Read-only integrity poll for an operations worker; never send customer messages."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from direct_forge_policy import DirectForgeDenied, checked_qa, safe_path

PERIOD = 600
WATCHED = {
    "policy.json": ("policy.json",),
    "qa manifest": ("qa", "sales_handler", "manifest.sha256"),
    "sales rules": ("rules", "sales_rules.json"),
}
HEX = re.compile(r"[0-9a-f]{64}")
LIMIT = 1024 * 1024


def read_limited(path):
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("oversize integrity input")
    return data


def expected(project, ledger):
    """The ledger must be operator-controlled and readable, not writable, by the watcher."""
    project, ledger = Path(project).resolve(strict=True), Path(ledger).absolute()
    if ledger.resolve(strict=True) != ledger or ledger.is_relative_to(project):
        raise ValueError("baseline ledger is not separate from the project")
    data = json.loads(read_limited(ledger))
    baseline = data["baseline"]
    if set(baseline) != set(WATCHED) or any(
            not isinstance(x, str) or not HEX.fullmatch(x) for x in baseline.values()):
        raise ValueError("incomplete baseline")
    current = dict(baseline)
    tickets = set()
    for row in data.get("authorized_changes", []):
        key, ticket = row["target"], row["ticket"]
        identity = (key, ticket)
        if (key not in current or row.get("source") not in {"owner", "approved_forge"}
                or not isinstance(ticket, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", ticket)
                or identity in tickets or current[key] != row.get("before")
                or not isinstance(row.get("after"), str) or not HEX.fullmatch(row["after"])):
            raise ValueError("untrusted or inconsistent transition")
        tickets.add(identity)
        current[key] = row["after"]
    return current


def deviations(project, ledger):
    pinned = expected(project, ledger)
    findings = {}
    for label, parts in WATCHED.items():
        try:
            path = safe_path(project, parts)
            actual = sha256(read_limited(path)).hexdigest()
            if actual != pinned[label]:
                findings[label] = "hash mismatch"
        except (OSError, ValueError, RuntimeError):
            findings[label] = "unavailable"
    if "qa manifest" not in findings:
        try:
            checked_qa(project, pinned["qa manifest"])
        except (OSError, DirectForgeDenied, RuntimeError):
            findings["qa artifacts"] = "manifest verification failed"
    return findings


@dataclass
class IntegrityPoll:
    last_check: float = float("-inf")
    last_posted: tuple = ()

    def tick(self, project, ledger, now, post):
        """Use a monotonic clock and a trusted operations-room-only callback."""
        if now - self.last_check < PERIOD:
            return "not_due"
        self.last_check = now
        try:
            problems = deviations(project, ledger)
        except (OSError, ValueError, TypeError, AttributeError, KeyError, RuntimeError):
            problems = {"operator integrity ledger": "unavailable or inconsistent"}
        signature = tuple(sorted(problems.items()))
        if problems and signature != self.last_posted:
            # Do not include observed hashes, contents, or any candidate tool inputs.
            text = "파일 무결성 경보: " + "; ".join(f"{k} ({v})" for k, v in signature)
            post("ops", text)
        self.last_posted = signature
        return "changed" if signature else "verified"
