"""Online, out-of-time evaluation of transparent Round 4 ranking surrogates."""

from collections import Counter
from hashlib import sha256
from itertools import combinations, groupby


ALERT_THRESHOLD = 0.985  # Rounds to 99 percent at whole-percent precision.
ALERT_SNAPSHOTS = 5
ALERT_PAIRS = 500
FAMILIES = {
    "cash": ("cash",),
    "book": ("book",),
    "cash_stock": ("cash", "stock_cost"),
    "sales_4h": ("cash", "stock_cost", "receipts", "sales_4h"),
    "sales_6h": ("cash", "stock_cost", "receipts", "sales_6h"),
    "sales_8h": ("cash", "stock_cost", "receipts", "sales_8h"),
    "sales_12h": ("cash", "stock_cost", "receipts", "sales_12h"),
    "loss_and_sales": ("cash", "receipts", "sales_6h", "-expiry_share", "-storage"),
}
START = {"cash": 0.706, "stock_cost": 0.016, "receipts": 0.047, "sales_6h": 0.231}


def signature(order):
    return sha256("\0".join(order).encode("utf-8")).hexdigest()[:20]


def vectors(frame, terms):
    result = {name: [] for name in frame["order"]}
    count = len(result)
    for term in terms:
        key = term.removeprefix("-")
        direction = -1 if term.startswith("-") else 1
        ordered = sorted(result, key=lambda name: frame["features"][name][key])
        index, column = 0, {}
        for _, names in groupby(ordered, key=lambda name: frame["features"][name][key]):
            bucket = tuple(names)
            p = (2 * index + len(bucket) - 1) / max(1, count - 1) - 1
            for name in bucket:
                column[name] = direction * p
            index += len(bucket)
        for name, values in result.items():
            values.append(column[name])
    return result


def simplex(values):
    """Euclidean projection onto nonnegative weights that sum to one."""
    total, threshold = 0.0, 0.0
    for index, value in enumerate(sorted(values, reverse=True), 1):
        total += value
        if value > (total - 1) / index:
            threshold = (total - 1) / index
    return [max(0.0, value - threshold) for value in values]


def learn(history, terms):
    if len(terms) == 1:
        return [1.0]
    base = [START.get(term, 0.03) for term in terms]
    base = [number / sum(base) for number in base]
    if not history:
        return base
    dimension = len(terms)
    mean = [0.0] * dimension
    gram = [[0.0] * dimension for _ in terms]
    count = 0
    for frame in history[-16:]:
        ranked = vectors(frame, terms)
        for higher, lower in combinations(frame["order"], 2):
            diff = [x - y for x, y in zip(ranked[higher], ranked[lower])]
            count += 1
            for i, element in enumerate(diff):
                mean[i] += element
                for j in range(i + 1):
                    gram[i][j] += element * diff[j]
    if not count:
        return base
    anchor = 0.12
    target = [value / count + anchor * prior for value, prior in zip(mean, base)]
    matrix = [[gram[max(i, j)][min(i, j)] / count + (anchor if i == j else 0)
               for j in range(dimension)] for i in range(dimension)]
    step = 1 / max(sum(abs(value) for value in row) for row in matrix)
    weights = base
    for _ in range(45):
        weights = simplex([value - step * (sum(a * b for a, b in zip(row, weights)) - b)
                           for value, row, b in zip(weights, matrix, target)])
    return weights


def predict(frame, terms, weights):
    score = vectors(frame, terms)
    joined = frame["joined"]
    return sorted(frame["order"], key=lambda key: (-round(sum(a * b for a, b in zip(score[key], weights)), 10),
                                                    joined[key], key))


def compare(actual, predicted):
    position = {key: index for index, key in enumerate(predicted)}
    return {"right": sum(position[a] < position[b] for a, b in combinations(actual, 2)),
            "pairs": len(actual) * (len(actual) - 1) // 2}


def compare_changes(previous, frame, forecast):
    if not previous:
        return {"right": 0, "pairs": 0}
    actual_then = {name: i for i, name in enumerate(previous["order"])}
    predicted_then = {name: i for i, name in enumerate(previous["predicted"])}
    predicted_now = {name: i for i, name in enumerate(forecast)}
    common = [name for name in frame["order"] if name in actual_then]
    flips = [(a, b) for a, b in combinations(common, 2) if actual_then[a] > actual_then[b]]
    right = sum(predicted_then[a] > predicted_then[b] and predicted_now[a] < predicted_now[b] for a, b in flips)
    return {"right": right, "pairs": len(flips)}


def totals(rows):
    right, pairs = (sum(row[key] for row in rows) for key in ("right", "pairs"))
    return {"right": right, "pairs": pairs, "rate": right / pairs if pairs else None}


def update(state, frame):
    """Score the new ranks before fitting them, then update the next forecast."""
    history = state.setdefault("history", [])
    checks = state.setdefault("checks", [])
    previous = history[-1] if history else None
    if previous and (frame["at"] <= previous["at"] or frame["cursor"] < previous["cursor"]):
        raise ValueError("out-of-order objective sample")
    # Only previous held-out outcomes can choose which candidate faces this board.
    selection = {name: totals([row["models"][name] for row in checks[-8:]]) for name in FAMILIES}
    selected = max(FAMILIES, key=lambda name: (selection[name]["rate"] or 0, name == "sales_6h", name))
    fitted = {name: learn(history, terms) for name, terms in FAMILIES.items()}
    forecasts = {name: predict(frame, terms, fitted[name]) for name, terms in FAMILIES.items()}
    metrics = {name: compare(frame["order"], predicted) for name, predicted in forecasts.items()}
    chosen = forecasts[selected]
    flips = compare_changes(previous, frame, chosen)
    if flips["pairs"] and len(frame["order"]) >= 20:
        checks.append({"at": frame["at"], "signature": signature(frame["order"]), "selected": selected,
                       "models": metrics, "result": metrics[selected], "flips": flips})
        del checks[:-40]
    revisions = {row["signature"]: row for row in checks[-20:]}
    validation_rows = list(revisions.values())
    validated = totals([row["result"] for row in validation_rows])
    flip_total = totals([row["flips"] for row in validation_rows])
    instant = totals([metrics[selected]])
    ready = (len(validation_rows) >= ALERT_SNAPSHOTS and validated["pairs"] >= ALERT_PAIRS
             and validated["rate"] >= ALERT_THRESHOLD)
    if ready and not state.get("threshold_crossed"):
        state["alert"] = {"id": f"objective-{frame['at']}", "at": frame["at"], "rate": validated["rate"],
                          "checks": len(validation_rows), "pairs": validated["pairs"], "desktop_requested": False}
    state["threshold_crossed"] = ready
    history.append({**frame, "predicted": chosen})
    del history[:-24]
    next_weights = learn(history, FAMILIES[selected])
    status = {"type": "objective_status_v1", "observed_at": frame["at"], "cursor": frame["cursor"],
              "shop_count": len(frame["order"]), "candidate": selected,
              "weights": dict(zip(FAMILIES[selected], next_weights)), "instant": instant,
              "validated": validated, "flips": flip_total, "checks": len(validation_rows),
              "threshold": ALERT_THRESHOLD, "minimum_checks": ALERT_SNAPSHOTS,
              "official_own": frame["order"].index("seochanit") + 1 if "seochanit" in frame["order"] else None,
              "predicted_own": chosen.index("seochanit") + 1 if "seochanit" in chosen else None,
              "alert": state.get("alert")}
    state["status"] = status
    return status
