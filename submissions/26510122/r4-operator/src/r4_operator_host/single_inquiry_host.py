"""One read-only inventory snapshot, one inference, native factual rendering."""
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
from time import monotonic
from inquiry_selector import SingleInquirySelector, SelectionError
from decisions import DecisionsClient, DecisionsError
from public_alternatives_host import stock_bytes
from public_catalogue_snapshot_host import CatalogueError

def private_key(path):
    path = Path(path)
    before = path.lstat()
    if (path.resolve(strict=True) != path or not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid() or before.st_nlink != 1
            or stat.S_IMODE(before.st_mode) != 0o600 or before.st_size > 8192):
        raise ValueError("unprotected decision credential")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "r") as stream:
        held = os.fstat(stream.fileno())
        if (held.st_dev, held.st_ino) != (before.st_dev, before.st_ino):
            raise ValueError("credential changed")
        values = {}
        for line in stream:
            if line.startswith("OPENAI_API_KEY="):
                values["key"] = line.partition("=")[2].strip()
    key = values.get("key")
    if not key:
        raise ValueError("decision credential missing")
    return key

def provider_config(path):
    if path is None or not path.exists():
        return "classroom"
    raw = stock_bytes(path)
    value = json.loads(raw)
    if set(value) != {"provider"} or value["provider"] not in {"classroom", "decisions"}:
        raise ValueError("invalid inquiry provider")
    return value["provider"]

class ScopedSingleInquiry:
    def __init__(self, catalogue, worker, stock_path, *, provider_path=None, key_path=None,
                 provider=None, api_key=None, decisions_client=None):
        self.catalogue, self.worker, self.stock_path = catalogue, worker, stock_path
        self.provider_path, self.key_path = provider_path, key_path
        self.provider, self.api_key = provider, api_key
        self.decisions_client = decisions_client

    def answer(self, text, model, *, timeout):
        started = monotonic()
        timings = {}
        raw, document = self.catalogue.supplier()
        observed, valid = document["observed_at"], document["valid_until"]
        clock = self.catalogue.clock
        if not observed <= clock() < valid:
            raise CatalogueError("cache_stale")
        stock = stock_bytes(self.stock_path)
        snapshot = sha256(raw).hexdigest()

        def invoke(args):
            remaining = min(5, timeout - (monotonic() - started), valid - clock())
            if remaining <= 0:
                raise CatalogueError("flow_deadline")
            return self.worker(args=args, snapshot=raw, stock=stock, timeout=remaining)

        begin = monotonic()
        prepared = invoke({"op": "prepare"})
        timings["prepare_seconds"] = monotonic() - begin
        if (prepared.get("status") != "ready" or prepared.get("snapshot_sha256") != snapshot
                or prepared.get("coverage", {}).get("complete") is not True
                or prepared.get("coverage", {}).get("omitted") != 0):
            raise CatalogueError("hierarchy_unavailable")
        provider = self.provider or provider_config(self.provider_path)
        # Capacity fallback is decided before either inference starts. It never
        # adds a second provider call or silently drops inventory rows.
        question_count = 2 * len(prepared['rows']) + len({row[3] for row in prepared['rows'] if row[3] is not None}) + 1
        if provider == 'decisions' and question_count > 400:
            provider = 'classroom'
        remaining = min(30, timeout - (monotonic() - started) - 5)
        if remaining <= 0:
            raise CatalogueError("flow_deadline")
        begin = monotonic()
        if provider == "classroom":
            selection = SingleInquirySelector(model=model).select(text, prepared, timeout=remaining)
        elif provider == "decisions":
            key = self.api_key or private_key(self.key_path)
            selector = SingleInquirySelector(decisions=self.decisions_client or DecisionsClient())
            def decide(limit):
                return selector.select(text, prepared, timeout=limit, api_key=key)
            bound = getattr(model, "run_once", None)
            if not callable(bound):
                raise CatalogueError("decision_budget_unavailable")
            selection = bound(decide, timeout=remaining)
        else:
            raise CatalogueError("invalid_provider")
        timings["model_seconds"] = monotonic() - begin
        items = [{"group_id": group["group_id"], **item}
                 for group in selection["groups"] for item in group["selected"]]
        decision_snapshot = snapshot
        newest, new_document = self.catalogue.supplier()
        fresh_stock = stock_bytes(self.stock_path)
        # A regular observation refresh must not fail an otherwise unchanged
        # selection. Rebind only immutable selected identity; native render
        # rechecks current paired reservations, grade, price and expiry.
        if newest != raw:
            if not items:
                raise CatalogueError("snapshot_changed")
            old_nodes = {node['id']: node['path'] for node in prepared['nodes']}
            old_rows = {(row[0].upper(), row[1], row[4]): (row[2], old_nodes.get(row[3]))
                        for row in prepared['rows']}
            for item in items:
                key = item['sku'].upper(), item['grade'], item['price_credits']
                units = [u for u in new_document['units']
                         if (u['sku'].upper(),u['grade'],u['price_credits']) == key
                         and u['state'] == 'available']
                if not units or any((u['name'],u['category_path']) != old_rows[key] for u in units):
                    raise CatalogueError("snapshot_changed")
        try:
            pair = json.loads(fresh_stock)
            if (pair['schema'] != 'outseop-r4.public-stock-state.v1'
                    or pair['snapshot'] != sha256(newest).hexdigest()
                    or pair['observed_at'] != new_document['observed_at']
                    or pair['valid_until'] != new_document['valid_until']):
                raise ValueError()
        except (KeyError, TypeError, ValueError):
            raise CatalogueError("snapshot_changed") from None
        raw, document, stock = newest, new_document, fresh_stock
        observed, valid = document['observed_at'], document['valid_until']
        snapshot = sha256(raw).hexdigest()
        if not observed <= clock() < valid:
            raise CatalogueError("cache_stale")
        begin = monotonic()
        result = invoke({"op": "render", "snapshot_sha256": snapshot, "items": items})
        timings["render_seconds"] = monotonic() - begin
        if (result.get("status") != "rendered" or result.get("snapshot_sha256") != snapshot
                or result.get("payment_request") != {"status": "not_issued"}
                or result.get("conditions_verified") is not False):
            raise CatalogueError("hierarchy_render_failed")
        # Model-written descriptions are never presented as verified product facts.
        # Only verbatim inquiry fragments are quoted, always as unverified.
        lines = []
        nodes = {node["id"]: node["path"] for node in prepared["nodes"]}
        for group in selection["groups"]:
            label = group["source_span"]
            if label is None:
                path = nodes.get(group["category_id"])
                label = " / ".join(path) if path else None
            if label:
                status = ("관련 재고 후보를 아래에 안내합니다. 조건 충족은 미확인입니다."
                          if group["selected"] else "이 요청에 맞는 재고를 확인하지 못했습니다.")
                lines.append("문의 항목 「" + label + "」: " + status)
            conditions = group["unverified_conditions"]
            if conditions:
                spans = list(dict.fromkeys(row["source_span"] for row in conditions))
                lines.append("미확인 조건: " + " · ".join("「" + span + "」" for span in spans))
        prefix = "\n".join(lines)
        reply = (prefix + "\n\n" if prefix else "") + result["reply"]
        if len(reply) > 9000 or monotonic() - started >= timeout or not observed <= clock() < valid:
            raise CatalogueError("flow_deadline")
        facts = result.get("products", [])
        expected = {(item['group_id'], item['sku'].upper(), item['grade'], item['price_credits']) for item in items}
        if (not isinstance(facts, list) or len(facts) != len(expected)
                or {(row['group_id'], row['sku'].upper(), row['grade'], row['price_credits']) for row in facts} != expected):
            raise CatalogueError("hierarchy_render_failed")
        return {"reply": reply, "products": facts, "payment_request": {"status": "not_issued"},
                "snapshot": snapshot, "decision_snapshot": decision_snapshot, "provider": provider, "model_calls": 1,
                "source_rows": len(prepared["rows"]), "coverage": prepared["coverage"],
                "selection": selection, "timings": timings}
