# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""An in-process connection candidate for the pinned R4 replay only."""

from dataclasses import replace
from hashlib import sha256

from adapter_checkout import (
    CheckoutTurn, OfferProof, capture_verified_claim, evaluate_issue, normalize_offer,
)
from checkout_evidence import Ingress
from checkout_release_adapter import current_turn_gate
from checkout_turn import build_current_lines, render_current_turn


def stage_mixed_retry(source):
    """Make verified new purchases independent of the earlier payment check in replay."""
    early_return = "    if len(received)!=1:\n        return replacement\n    next_scope="
    independent = "    if len(received)!=1:\n        received=[]\n    next_scope="
    if source.count(early_return) != 1:
        raise ValueError("the pinned mixed-reissue reply shape is not present")
    return source.replace(early_return, independent, 1)


def stage_mixed_guard(source):
    """Isolated hot-forge companion for independent lines in a mixed reissue."""
    start = source.index("def attested_mixed_retry(")
    end = source.index("\n\ndef run(", start)
    block = source[start:end]
    anchor = "    local=Path('state')\n"
    if block.count(anchor) != 1 or block.count("return []") != 3:
        raise ValueError("the pinned mixed-reissue guard shape is not present")
    block = block.replace(anchor, """    local=Path('state')
    independent={
        item:terms for item,terms in scope['allowed'].items() if item!=target
    }
    permits={**scope,'allowed':independent}
    other=[offer for offer in offers if (row:=stock.get(offer.get('unit')))
           and not intent['turn_item_matches'](row,target)
           and intent['turn_permitted'](row,offer,permits)]
""", 1)
    block = block.replace("return []", "return other")
    block = block.replace("    other=[]\n", "")
    block = block.replace("        else:\n            other.append(offer)\n", "")
    block = block.replace("return selected[:1]+other if selected else []", "return selected[:1]+other")
    return source[:start] + block + source[end:]


class ConnectedReplay:
    """Carry one raw request and the old issuer's authenticated facts.

    Nothing here performs inventory reads, payment checks or signing. In the
    replay the closures are attached to the existing owners of those operations.
    The running Toolbox launches tools in another process, so these callbacks
    alone are not a production transport.
    """

    def __init__(self, task, raw, now, catalog, intent, *, bound_scope=None, previous=(), history=(), review=None):
        ingress = Ingress.begin(task)
        self.current = CheckoutTurn(task, ingress.turn, now,
                                    build_current_lines(raw, catalog, intent, bound_scope=bound_scope,
                                                        now=now, task=task, previous=previous,
                                                        history=history, review=review), {})
        self.proofs = {}
        self.issued = {}

    def eligible_batch(self, candidates, *, recovery=None):
        """Select units from the existing locked, priced and eligible pool."""
        scoped = self.current
        prior_digest = None
        if recovery is not None:
            prior_digest, prior = recovery
            scoped = replace(scoped, prior={**scoped.prior, prior_digest: prior})
        proposals = []
        proofs = dict(self.proofs)
        for unit, price in candidates:
            # These proposed references never reach delivery. The existing
            # emitter signs the selected units and verifies that result.
            ref = "eligible-unit:" + unit["unit"]
            claim = {"digest": ref, "task": scoped.task, "sku": unit["sku"], "unit": unit["unit"],
                     "grade": unit["grade"], "price": price, "iat": scoped.now,
                     "market_certificate": unit.get("cert")}
            proposals.append(claim)
            proofs[ref] = OfferProof(scoped.turn, True, True, unit, prior_digest=prior_digest,
                                     payment_state="unpaid" if prior_digest else None)
        verdict = evaluate_issue(scoped, [*self.issued.values(), *proposals], proofs)
        allowed = set(verdict["allow"])
        return [claims["unit"] for claims in proposals if claims["digest"] in allowed]

    def remember_issued(self, ticket, unit, price, *, recovery=None):
        """Accept output only from emit after that emitter verifies the signature."""
        token = ticket["checkout_jwt"]
        digest = sha256(token.encode()).hexdigest()
        claim = capture_verified_claim(token, digest)
        if (claim["task"], claim["unit"], claim["sku"], claim["grade"], claim["price"]) != (
                self.current.task, unit["unit"], unit["sku"], unit["grade"], price):
            raise ValueError("existing issuer facts and signed output disagree")
        previous = None
        if recovery is not None:
            previous, prior = recovery
            self.current = replace(self.current, prior={**self.current.prior, previous: prior})
        self.issued[digest] = claim
        self.proofs[digest] = OfferProof(self.current.turn, True, True, unit, prior_digest=previous,
                                         payment_state="unpaid" if previous else None)
        return digest

    def wrap_emit(self, emit, *, recovery=None):
        """Bind the policy to the pinned ticket emitter without replacing its signer."""
        def connected(kit, task, group_stock, prices, cap, budget, spent, holds, root, now, policy,
                      text, lines, checks, rows, tickets, ab, accepted_c, denied, codes, verify, block):
            if task != self.current.task:
                raise ValueError("wrong fixture task at the issuer")
            candidates = [(unit, prices[unit["unit"]]["price"]) for unit in group_stock]
            selected = set(self.eligible_batch(candidates, recovery=recovery))
            stock = {unit["unit"]: unit for unit, _ in candidates if unit["unit"] in selected}
            before = len(tickets)
            result = emit(kit, task, list(stock.values()), prices, cap, budget, spent, holds, root, now,
                          policy, text, lines, checks, rows, tickets, ab, accepted_c, denied, codes,
                          verify, block)
            for ticket in tickets[before:]:
                unit = stock[ticket["unit"]]
                self.remember_issued(ticket, unit, prices[unit["unit"]]["price"], recovery=recovery)
            return result
        return connected

    def final_gate(self, verified_current, *, now=None):
        """Reuse the final authenticated unit/hold facts from the replay."""
        current = replace(self.current, now=now) if now is not None else self.current
        proofs = {}
        for digest, old in self.proofs.items():
            row = verified_current.get(digest)
            if row is None:
                continue
            checked = replace(old, stock=row, available=True)
            claim = self.issued[digest]
            if normalize_offer(claim, checked)["available"]:
                proofs[digest] = checked
        return current_turn_gate(current, proofs)

    def renderer(self, quotes, checked_skus, recovery_states=None):
        def render(kept, verdict):
            approved = []
            for offer, _ in kept:
                digest = offer["digest"]
                if proof := self.proofs.get(digest):
                    verified = normalize_offer(self.issued[digest], proof)
                    approved.append({**verified, "name": proof.stock["name"]})
            return render_current_turn(self.current, quotes, checked_skus,
                                       verdict.get("matched", {}), approved, include_order_lines=False,
                                       recovery_states=recovery_states)
        return render
