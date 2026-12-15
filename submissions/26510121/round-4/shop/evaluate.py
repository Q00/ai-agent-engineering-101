"""Compare mature, prospectively paired policy trials using the shop reward."""

from dataclasses import dataclass
from math import fsum, isfinite, sqrt
from statistics import stdev


@dataclass(frozen=True)
class Pair:
    pair_id: str
    epoch: str
    role: str
    baseline: str
    candidate: str
    base_cash: int
    candidate_cash: int
    mature: bool


def assess(pairs, *, epoch, role, baseline, candidate, min_pairs=20, min_gain=0):
    """Input cash must come from matched, independently randomized blocks."""
    if min_pairs < 2 or not isfinite(min_gain) or min_gain < 0 or baseline == candidate:
        raise ValueError("invalid policy comparison")
    by_id = {}
    for pair in pairs:
        if (pair.epoch, pair.role, pair.baseline, pair.candidate) != (epoch, role, baseline, candidate):
            continue
        if not pair.mature:
            continue
        if not pair.pair_id or type(pair.base_cash) is not int or type(pair.candidate_cash) is not int:
            raise ValueError("invalid mature comparison")
        if pair.pair_id in by_id and by_id[pair.pair_id] != pair:
            raise ValueError("conflicting trial results")
        by_id[pair.pair_id] = pair
    n = len(by_id)
    if n < min_pairs:
        return {"decision": "keep", "reason": "insufficient_mature_pairs", "pairs": n}
    deltas = [pair.candidate_cash - pair.base_cash for pair in by_id.values()]
    mean = fsum(deltas) / n
    # A screening margin for bounded live rollout, not proof of causal lift or a sequential test.
    margin = 2.1 * stdev(deltas) / sqrt(n)
    lower = mean - margin
    return {
        "decision": "eligible_for_review" if lower > min_gain else "keep",
        "pairs": n, "mean_cash_gain": mean, "screening_lower_gain": lower,
    }
