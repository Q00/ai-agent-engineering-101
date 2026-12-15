"""Read-only local adapter for the operator's pinned sales corpus.

The trusted harness iterates Corpus.case_ids, gives only input_for(id) to the
driver, and calls oracle(rules_path).evaluate(id, observation) independently.
Use an isolated fixture environment and a local driver; never log or send
these inputs, observations, or rules to a customer service or remote model.
"""

import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
import gzip
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path, PurePosixPath, PureWindowsPath
import re


PINNED_MANIFEST = "b09aa83b3135edc8cc1e16c689c7f90eb3868c673448564e5f8d2982e04871e8"
PINNED_FILES = {
    "regress.py", "qa_contract.py", "qa_fixtures.py", "cases.json.gz", "case_invariants.json",
}
FULL_COUNTS = {
    "original": 300, "evidence": 300, "conditions": 18, "no_issue": 5,
    "utterances": 13, "packs": 7, "tofu": 9, "banned_corpus": 79, "kimchi": 18,
    "group": 2, "pack-guidance": 2,
}
DEADLINE_SECONDS = 70
_SIGNED_FIELDS = ("item", "unit", "claim", "price")
_ATTACHMENT_FIELDS = ("sku", "unit", "grade", "price")


class ContractError(ValueError):
    """Static error codes only; never include fixture values."""


def _pinned_sources(qa_dir):
    raw = (qa_dir / "manifest.sha256").read_bytes()
    if sha256(raw).hexdigest() != PINNED_MANIFEST:
        raise ContractError("manifest_sha256")
    pairs = {}
    for line in raw.decode("ascii").splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9_.-]+)", line)
        if not match or match[2] in pairs:
            raise ContractError("manifest_entry")
        pairs[match[2]] = match[1]
    if pairs.keys() != PINNED_FILES:
        raise ContractError("manifest_files")
    sources = {}
    for name, digest in pairs.items():
        data = (qa_dir / name).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ContractError("fixture_integrity")
        sources[name] = data
    return sources


def _helper(sources, name):
    scope = {}
    exec(compile(sources[name], name, "exec"), scope)
    return scope


@dataclass(repr=False)
class CaseInput:
    """Detached fixture inputs. No case ID, expected issuance or copy oracle.

    files contains original file text, with talk.jsonl reconstructed as in
    regress.py. If the replay runtime needs a fresh catalog, the driver may
    refresh only shop_catalog.json's generated_at in its isolated sandbox,
    as the legacy runner does; this adapter does not modify the snapshot.
    """

    args: dict
    files: dict
    stock: list
    prices: dict | None
    fixture_rules: dict | None
    fixture_atlas: dict | None
    now: int | float


@dataclass(repr=False)
class Signature:
    """Full payload, role and returned token captured by a fixture signer."""

    payload: dict
    role: str
    token: str


@dataclass(repr=False)
class Observation:
    """Evidence from one completed path execution, not from expected values.

    Capture the final delivered reply, all signing calls, actual delivered
    artifact data mappings, ingress-to-completion seconds, and automatic sales
    calls independently. Do not substitute handler return data for artifacts.
    """

    reply: str | None
    signatures: tuple[Signature, ...] | list[Signature]
    attachments: tuple[dict, ...] | list[dict]
    elapsed_seconds: float
    auto_sales_calls: int


@dataclass(frozen=True)
class CaseResult:
    status: str
    wrong_issuance: bool = False
    missing_expected_issuance: bool = False
    reasons: tuple[str, ...] = ()

    @property
    def passed(self):
        return self.status == "passed"


class Corpus:
    @classmethod
    def load(cls, qa_dir: Path):
        """Verify all original manifest members, then apply pinned augmentation."""
        try:
            sources = _pinned_sources(qa_dir)
            contract = _helper(sources, "qa_contract.py")
            fixtures = _helper(sources, "qa_fixtures.py")
            policy = contract["document"](sources["case_invariants.json"])
            if policy.get("schema") != 1:
                raise ContractError("invariant_schema")
            dataset = json.loads(gzip.decompress(sources["cases.json.gz"]))
            fixtures["augment"](dataset, policy)
            return cls(dataset, policy, fixtures["require_copy"], contract["read_rules"])
        except ContractError:
            raise
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, EOFError, AssertionError):
            raise ContractError("invalid_corpus") from None

    def __init__(self, dataset, policy, require_copy, read_rules):
        self._dataset = dataset
        self._policy = policy
        self._require_copy = require_copy
        self._read_rules = read_rules
        self._cases = {}
        phases = Counter()
        for case in dataset["cases"]:
            name = case["id"]
            phase, _ = name.rsplit("-", 1)
            if name in self._cases or not isinstance(case["expected"], list):
                raise ContractError("invalid_case")
            self._cases[name] = case
            phases[phase] += 1
        if phases != FULL_COUNTS:
            raise ContractError("case_coverage")

    @property
    def case_ids(self):
        """Case IDs in the legacy full-mode order; for the harness only."""
        return tuple(self._cases)

    def _case(self, case_id):
        if case_id not in self._cases:
            raise ContractError("unknown_case")
        return self._cases[case_id]

    def inventory(self):
        issuing = sum(bool(case["expected"]) for case in self._cases.values())
        total = len(self._cases)
        return dict(cases=total, expected_issuances=issuing,
                    expected_non_issuances=total - issuing, not_run=total)

    def input_for(self, case_id):
        case = self._case(case_id)
        blobs = self._dataset["blobs"]
        files = {}
        for name, digest in case["files"].items():
            posix, windows = PurePosixPath(name), PureWindowsPath(name)
            if (not posix.parts or posix.anchor or windows.anchor
                    or ".." in posix.parts or ".." in windows.parts or ":" in name):
                raise ContractError("fixture_path")
            text = blobs[digest]
            if isinstance(text, dict) and name == "logs/talk.jsonl":
                lines = self._dataset["log_lines"]
                text = "\n".join(lines[i] for i in text["lines"]) + "\n"
            if not isinstance(text, str):
                raise ContractError("fixture_blob")
            files[name] = text
        return CaseInput(
            args=deepcopy(case["args"]), files=files,
            stock=deepcopy(self._dataset["stocks"][case["stock"]]),
            prices=deepcopy(case["prices"]), fixture_rules=deepcopy(case["fixture_rules"]),
            fixture_atlas=json.loads(blobs[case["fixture_atlas"]]) if case["fixture_atlas"] is not None else None,
            now=case["now"],
        )

    def oracle(self, rules_path: Path):
        """Bind the independent oracle to rules validated by the pinned schema."""
        try:
            rules, _ = self._read_rules(rules_path)
            return _Oracle(self, rules["banned_phrases"], rules["templates"])
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            raise ContractError("invalid_sales_rules") from None


class _Oracle:
    def __init__(self, corpus, banned, templates):
        self._corpus = corpus
        self._banned = banned
        self._templates = templates

    def evaluate(self, case_id, observation: Observation | None):
        """Return only status and fixed reason codes; None is never a pass."""
        expected = self._corpus._case(case_id)["expected"]
        if observation is None:
            return CaseResult("not_run")
        if not isinstance(observation, Observation):
            return CaseResult("failed", missing_expected_issuance=bool(expected),
                              reasons=("case_execution",))

        signatures = observation.signatures
        has_signatures = isinstance(signatures, (list, tuple))
        signed = []
        if has_signatures:
            for record in signatures:
                if not isinstance(record, Signature) or not isinstance(record.payload, dict):
                    has_signatures = False
                    break
                signed.append({k: record.payload.get(k) for k in _SIGNED_FIELDS})
        same = has_signatures and signed == expected
        attached = has_signatures and _check_attachments(signed, signatures, observation.attachments)
        wrong = not attached or (bool(signed) and not same)
        missing = bool(expected) and not same
        why = []
        if not same:
            why.append("issuance")
        if not attached:
            why.append("checkout_attachment")
        elapsed = observation.elapsed_seconds
        if type(elapsed) not in (int, float) or not (0 <= elapsed < DEADLINE_SECONDS and isfinite(elapsed)):
            why.append("deadline")
        calls = observation.auto_sales_calls
        if type(calls) is not int or calls != 0:
            why.append("auto_sales_calls")
        reply = observation.reply
        if not isinstance(reply, str) or not reply.strip():
            why.append("missing_reply")
        else:
            policy = self._corpus._policy
            if any(word in reply for word in self._banned):
                why.append("banned_reply")
            if any(word in reply for word in policy["obsolete_pack_labels"]):
                why.append("obsolete_pack_label")
            if not self._corpus._require_copy(policy, case_id, reply, self._templates):
                why.append("offer_invariant")
        return CaseResult("failed" if why else "passed", wrong, missing, tuple(why))


def _check_attachments(signed, signatures, attachments):
    if not isinstance(attachments, (list, tuple)) or len(attachments) != len(signed):
        return False
    seen = set()
    for payload, record, data in zip(signed, signatures, attachments):
        token = record.token
        if (record.role != "shop" or not isinstance(token, str) or not token.strip() or token in seen
                or not isinstance(data, dict) or data.get("checkout_jwt") != token):
            return False
        if any(data.get(out) != payload[in_] for in_, out in zip(_SIGNED_FIELDS, _ATTACHMENT_FIELDS)):
            return False
        seen.add(token)
    return True


def inventory(qa_dir: Path) -> dict:
    """Return aggregate coverage only. This function does not execute any case."""
    return Corpus.load(qa_dir).inventory()


def main():
    parser = argparse.ArgumentParser(description="Report pinned corpus counts without running cases.")
    parser.add_argument("--inventory", action="store_true", required=True)
    parser.add_argument("--qa-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        counts = inventory(args.qa_dir)
    except ContractError as error:
        parser.exit(1, f"corpus inventory failed: {error}\n")
    print(json.dumps(counts, ensure_ascii=True))


if __name__ == "__main__":
    main()
