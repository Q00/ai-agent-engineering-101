"""Create (not enqueue) the two reviewed pack-limit replacement requests."""
import argparse
import json
from pathlib import Path
import shutil
import time
from uuid import uuid4

from approved_forge import FILES, canonical, digest, non_a2a, validate
from forge_runner import parse_permission

BASE = {
    "supply_stock": (8, "46a79f968271b4c84d0f741f836d9ad741e1a60125e42e02ed290c24cf6d3dbb"),
    "supply_batch": (2, "3e58d61762e260e17f40c9b678dd623dc61d37d98948ff8284a0bedbbc625c45"),
}
SALES = "547313131a963fe5e112000ece61479ca2d766ec8d53436a42f7b891bef3af4c"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("check_output", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    log = args.check_output.read_text(encoding="utf-8-sig")
    if "Multi-tool Check passed; operating files unchanged" not in log:
        raise ValueError("multi-tool Check completion missing")
    rows = [json.loads(line) for line in log.splitlines() if line.startswith("{")]
    replay = next(row for row in rows if row.get("real_utterances") is True)
    issuances = [[241, "k1", "A", 668], [257, "e10", "A", 668]]
    if not (replay.get("sales_sha") == SALES and replay.get("replay_turns") == replay.get("matched_turns") == 300
            and replay.get("fixture_issuances") == issuances and replay.get("fixture_signed") == 2
            and replay.get("other_tool_calls") == replay.get("actual_paid") == 0):
        raise ValueError("replay does not match the audited historical set")
    verification = json.loads((args.source / "verification.json").read_bytes())
    now = int(time.time())
    args.destination.mkdir()
    published = {}
    for tool, (version, current) in BASE.items():
        files = {f: (args.source / tool / f).read_bytes() for f in FILES}
        hashes = {f: digest(b) for f, b in files.items()}
        if hashes != verification["sha256"][tool]:
            raise ValueError(f"fixture hash mismatch: {tool}")
        rid = uuid4().hex
        prior = {key: row for key, row in published.items()}
        bundle = digest(canonical({"name": tool, "version": version, "sha256": hashes}))
        if not any(row.get("bundle_sha") == bundle and row.get("passed") is True
                   and row.get("paid") == 0 for row in rows):
            raise ValueError(f"exact AppContainer result missing: {tool}")
        review = dict(request_id=rid, sales_version=81, sales_sha=SALES, replay_turns=300, matched_turns=300,
                      real_utterances=True, wrong_issuances=0, replacement_tool_calls=0,
                      actual_paid=0, fixture_signed=2, talk_cutoff=1796017730, check_sha=digest(args.check_output.read_bytes()),
                      mock_tests=verification["tests"][tool], appcontainer={"passed": True, "paid": 0, "bundle_sha": bundle},
                      audit=[{"turn": 241, "unit": "k1", "grade": "A", "price": 668,
                              "result": "Requested radish kimchi and a signed checkout if available; no pack or price cap."},
                             {"turn": 257, "unit": "e10", "grade": "A", "price": 668,
                              "result": "Eggs accepted and checkout requested for available items; no pack or price cap."}])
        if prior:
            review["sandbox_dependencies"] = {"supply_stock": prior["supply_stock"]["bundle_sha"]}
        meta = dict(schema=1, request_id=rid, tool=tool, expires_at=now + 6 * 3600,
                    base_bundle_sha=current, version=version, sha256=hashes, review_sha=digest(canonical(review)))
        pack = non_a2a(validate(meta, files, now), parse_permission)
        folder = args.destination / rid
        folder.mkdir()
        try:
            for name, raw in (*files.items(), ("approval.json", canonical(meta)), ("review.json", canonical(review))):
                with (folder / name).open("xb") as f:
                    f.write(raw)
            if {k: digest((folder / k).read_bytes()) for k in FILES} != hashes:
                raise ValueError("staged package changed")
        except BaseException:
            shutil.rmtree(folder)
            raise
        published[tool] = dict(request_id=rid, bundle_sha=pack.bundle_sha, expires_at=meta["expires_at"])
    print(json.dumps(published))


if __name__ == "__main__":
    main()
