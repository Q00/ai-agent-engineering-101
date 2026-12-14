# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Bind one resolved customer turn to verified evidence already produced in R4."""

from dataclasses import replace
import json
from pathlib import Path
import re
import runpy

from checkout_connected_replay import ConnectedReplay
from adapter_checkout import OfferProof
from checkout_scope import native_request_text
from checkout_turn_transport import checkout_transport, remember_ingress_binding


DIGEST = re.compile(r"[0-9a-f]{64}\Z")
ORDINARY_WINDOW = 1800


def configured_binding(toolbox, name, args, now):
    """Select the installed common binding only for native A2A with explicit activation."""
    if not name or name != toolbox.handler("a2a") or not isinstance(args, dict):
        return None
    task = args.get("task_id")
    raw = args.get("text")
    if not isinstance(task, str) or not task or not isinstance(raw, str) or not raw.strip():
        return None
    root = toolbox.root / "state"
    if not (root/"p1-checkout-presentation.json").is_file():
        return None
    try:
        policy = json.loads((root/"checkout-common-turn-95.json").read_bytes())
    except (OSError, ValueError):
        return None
    if not isinstance(policy, dict) or policy.get("enabled") is not True:
        return None
    from checkout_native_providers import catalog_snapshot
    catalog = catalog_snapshot(toolbox)
    if not catalog:
        return None
    intent = runpy.run_path(str(toolbox.root/"tools/shop_checkout_intent_filter/logic.py"))
    from checkout_review_bridge import old_mini_review
    binding = RuntimeCheckoutBinding(task,raw,now,catalog,intent,root,
        history=args.get("history"),
        review=lambda text,reason: old_mini_review(root,args,intent,text,reason))
    if not binding.current.lines:
        return None
    remember_ingress_binding(binding)
    return binding


def _tail_records(path):
    try:
        with path.open("rb") as stream:
            size = stream.seek(0, 2)
            stream.seek(max(0, size - 524288))
            if size > 524288:
                stream.readline()
            for payload in stream:
                try:
                    row = json.loads(payload)
                except (UnicodeError, ValueError):
                    continue
                if isinstance(row, dict):
                    yield row
    except OSError:
        return


def delivered_checkouts(root, task, now):
    """Read the existing audited delivery and issue index; never read bearer JWTs."""
    root = Path(root)
    if not isinstance(task, str) or not task:
        return ()
    delivered = set()
    foreign = set()
    for row in _tail_records(root / "checkout-delivery-audit.jsonl"):
        stamp = row.get("ts")
        if (row.get("result") != "ok" or type(stamp) is not int
                or not now - ORDINARY_WINDOW <= stamp <= now):
            continue
        digests = row.get("digests")
        if isinstance(digests, list):
            owner = delivered if row.get("task") == task else foreign
            owner.update(digest for digest in digests if isinstance(digest, str) and DIGEST.fullmatch(digest))
    delivered -= foreign
    indexed = {}
    conflicts = set()
    for row in _tail_records(root / "checkout-index.jsonl"):
        digest, stamp = row.get("digest"), row.get("ts")
        if (row.get("task", task) != task or not isinstance(digest, str) or digest not in delivered
                or type(stamp) is not int or not now - ORDINARY_WINDOW <= stamp <= now
                or row.get("grade") not in ("A", "B", "C")):
            continue
        if not isinstance(row.get("item"), str) or type(row.get("price")) is not int or row["price"] <= 0:
            continue
        fact = {"task": task, "digest": digest, "sku": row["item"], "grade": row["grade"],
                "price": row["price"], "delivered": True}
        if digest in indexed and indexed[digest] != fact:
            conflicts.add(digest)
        indexed[digest] = fact
    return tuple(fact for digest, fact in indexed.items() if digest not in conflicts)


def quote_evidence(rows, prices, holds, task, now):
    """Reuse the fulfillment kernel's authenticated units, priced and held rows."""
    facts = []
    for unit in rows:
        priced = prices.get(unit["unit"])
        valid_price = isinstance(priced, dict) and type(priced.get("price")) is int and priced["price"] > 0
        hold = holds.get(unit["unit"]) or {}
        reserved = hold.get("until", 0) > now and hold.get("task") != task
        cert = unit.get("cert") or {}
        signed = cert.get("cert", {}) if isinstance(cert, dict) else {}
        grade = signed.get("grade") if isinstance(signed, dict) and cert.get("sig") else None
        facts.append({"sku":unit["sku"], "unit":unit["unit"], "name":unit.get("name") or unit["sku"],
                      "kind":unit.get("kind"), "grade":unit.get("grade"),
                      "item_expires_at":unit.get("expires_at"), "certificate_grade":grade,
                      "price":priced["price"] if valid_price else None, "available":valid_price and not reserved,
                      "reason":"reserved" if reserved else None if valid_price else
                               "price_block" if unit["unit"] in prices else "quote_conditions_unconfirmed"})
    return tuple(facts)


class RuntimeCheckoutBinding:
    """Hold trusted same-turn facts until the existing final signature gate."""

    def __init__(self, task, raw, now, catalog, intent, root, *, review=None, history=()):
        self.replay = ConnectedReplay(task, raw, now, catalog, intent,
                                      previous=delivered_checkouts(root, task, now), history=history, review=review)
        self.native_text = native_request_text(raw, intent)
        self.quotes = ()
        self.checked_skus = frozenset()
        self.final_verification = None
        self.final_facts = None
        self.issuer_facts = {}
        self.recovery_states = {}

    @property
    def current(self):
        return self.replay.current

    def set_quote_snapshot(self, records, checked_skus):
        self.quotes = tuple(records)
        self.checked_skus = frozenset(checked_skus)

    def use_existing_final_verification(self, read):
        """Register the current snapshots returned by the native verification owner."""
        self.final_verification = read

    def ingest(self, tool, facts):
        for frame in facts:
            if (not isinstance(frame, dict) or frame.get("turn") != self.current.turn
                    or frame.get("task") != self.current.task):
                continue
            if tool == "shop_checkout_guard" and frame.get("kind") == "final":
                self.final_facts = (frame["units"], frame["holds"],
                                    (set(frame["sold"]), set(frame["settled_digests"])))
            if tool in ("shop_handler","shop_stock_delivery","shop_reply_recovery"):
                if frame.get("kind") == "quotes":
                    quotes = {row["unit"]: row for row in self.quotes}
                    quotes.update({row["unit"]: row for row in frame["quotes"]})
                    self.set_quote_snapshot(quotes.values(), self.checked_skus | set(frame["checked_skus"]))
                elif frame.get("kind") == "issued":
                    self.issuer_facts.update(frame["issued"])
                elif frame.get("kind") == "payment":
                    prior = frame.get("predecessor")
                    if prior in {line.get("previous_checkout") for line in self.current.lines
                                 if line["mode"] == "reissue"}:
                        if frame.get("state") == "settled" or prior not in self.recovery_states:
                            self.recovery_states[prior] = frame

    def accept_native_issues(self, authenticated_claims):
        for claim in authenticated_claims:
            digest = claim["digest"]
            fact = self.issuer_facts.get(digest)
            if not fact:
                continue
            unit = fact["unit"]
            if (unit["unit"],unit["sku"],unit["grade"],fact["price"]) != (
                    claim["unit"],claim["sku"],claim["grade"],claim["price"]):
                continue
            predecessor = None
            if fact["recovery"]:
                predecessor, prior = fact["recovery"]
                self.replay.current = replace(self.current, prior={**self.current.prior, predecessor: prior})
            self.replay.issued[digest] = claim
            self.replay.proofs[digest] = OfferProof(self.current.turn,True,True,unit,
                prior_digest=predecessor,payment_state="unpaid" if predecessor else None)

    def attest_issued(self, ticket, row, price, *, recovery=None):
        """The native emitter must already have verified this just-signed ticket."""
        return self.replay.remember_issued(ticket, row, price, recovery=recovery)

    def gate_and_body(self, inventory, holds, settled, now):
        """Use the current authenticated inventory and the existing reservation/settlement facts."""
        by_unit = {row["unit"]: row for row in inventory if row.get("status") == "stock"}
        settled_units, settled_digests = settled
        verified = {}
        for digest, claim in self.replay.issued.items():
            unit = claim["unit"]
            row = by_unit.get(unit)
            hold = holds.get(unit) or {}
            if (not row or unit in settled_units or digest in settled_digests
                    or hold.get("task") != self.current.task or hold.get("until", 0) <= now):
                continue
            verified[digest] = row
        return self.replay.final_gate(verified, now=now), self.replay.renderer(
            self.quotes, self.checked_skus, self.recovery_states)

    def tool_call(self, previous, toolbox, name, args):
        """The caller uses the existing native dispatch and can retain its evidence."""
        with checkout_transport(self.current):
            return previous(toolbox, name, args)

    def finish(self, previous, answer, address, root, origin, inventory, holds, settled, now, raw, recovered=False):
        gate, body = self.gate_and_body(inventory, holds, settled, now)
        return previous(answer, address, self.current.task, root, origin, recovered, now,
                        gate, raw, turn_body=body)

    def publish(self, previous, answer, address, root, origin, now, raw, recovered=False, native_gate=None):
        if self.final_verification is not None:
            inventory, holds, settled = self.final_verification()
            return self.finish(previous, answer, address, root, origin, inventory, holds, settled, now, raw, recovered)

        def gate(authenticated_claims):
            self.final_facts = None
            if native_gate is not None:
                native_gate(authenticated_claims)
            self.accept_native_issues(authenticated_claims)
            facts = self.final_facts or ([], {}, (set(),set()))
            decide, _ = self.gate_and_body(*facts, now)
            return decide(authenticated_claims)

        def body(kept, verdict):
            return self.replay.renderer(self.quotes, self.checked_skus, self.recovery_states)(kept, verdict)

        return previous(answer, address, self.current.task, root, origin, recovered, now,
                        gate, raw, turn_body=body)
