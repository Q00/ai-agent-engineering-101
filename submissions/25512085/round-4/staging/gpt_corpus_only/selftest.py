"""Small invented-only acceptance of the replay harness, not a model result."""

import argparse
import asyncio
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import time

from boundary import BoundaryError, case_projection, decode, encode, free_text, require
from replay import (KIT, LOGIC, RUNNER_SHA, TEST, install_bundle, install_offline, load_kit,
                    model_projection, review_digest, sha, turn, wrapper_file)
from run import BOOT, CONTRACT, CONTRACT_SHA, ROUND, STAGE, WINDOWS_TEMP, candidate_blobs, validate_summary

SKU = "G1234abcd"


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, filename)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


async def test(work, candidate, blobs, contract):
    runtime = ROUND / "kit"
    wrapper = wrapper_file(work, runtime)
    install_offline(work, wrapper)
    kit = load_kit(candidate, runtime)
    signs = Counter()
    args = dict(text=f"{SKU} B등급 하나 가격이 얼마인가요? 주소가 아닌 이더 주소가 없는 상품입니다.",
                task_id="fixture-original-task", context_id="fixture-original-context",
                claimed_from="fixture-original-buyer", history=[])
    # Sensitive/unclear raw input cannot get a model request.
    for value in (args["text"], "OTP 283614", "문 앞 9381", "eyJhbGciOi.abcd1234.efgh5678",
                  "주소: 강남대로 1", "-----BEGIN PRIVATE KEY-----"):
        try:
            free_text(value)
        except BoundaryError:
            signs["egress_refusals"] += 1
        else:
            raise AssertionError("synthetic_secret_accepted")
    args["text"] = f"fixture-original-buyer: {SKU} B등급 1개 가격만요."
    args["history"] = [{"them": f"{SKU} B등급 있나요?"}, {"you": "SECRET-SELLER-REPLY-synthetic"}]
    files = {"logs/talk.jsonl": "SECRET-OTHER-CUSTOMER-synthetic\n",
             "policy.json": '{"b_margin_pct":18}',
             "app/market-control/moving_avg_costs.json": '{"costs":{"G1234abcd":{"B":3000}}}'}
    stock = [dict(sku=SKU, name="합성 둥굴레차", unit="fixture-unit", kind="food", grade="B",
                  cost=2700, list_price=5000, hours_left=72, cert="SECRET-CERT-synthetic")]
    item = contract.CaseInput(args, files, stock, None, None, None, int(time.time()))
    projection, rows = model_projection(item)
    require("fixture-original" not in str(projection) and "SECRET" not in str((projection, rows)), "synthetic_scope")
    require(case_projection(dict(args, claimed_from=None))[0]["buyer"] is None, "synthetic_anonymous")
    reviewed = frozenset([review_digest(projection, rows)])

    def stage(n):
        root = work / n
        root.mkdir()
        install_bundle(root, blobs[LOGIC], blobs[TEST])
        return root

    def scripted(messages, budget):
        signs["fake_decisions"] += 1
        sent = encode(messages).decode()
        require("SECRET" not in sent and "fixture-original" not in sent and "checkout_jwt" not in sent[6500:],
                "synthetic_scope")
        event = json.loads(messages[1]["content"])["waiting"]
        require(event["buyer"] == "buyer-qa" and event["task_id"] == "task-qa" and 0 < budget < 70, "synthetic_scope")
        if len(messages) == 2:
            return '{"action":"shop_inventory","args":{"query":"둥굴레차"}}'
        emitted = decode(messages[-1]["content"].removeprefix("Observation: ").encode())
        require(emitted == {"ok": True, "items": rows}, "synthetic_stock")
        return encode(dict(action="sales_handler", args=dict(mode="quote", sku=SKU, grade="B",
                           quantity=1, task_id=event["task_id"]))).decode()

    obs, state, calls = await turn(kit, item, stage("quote"), wrapper, scripted, contract, reviewed=reviewed)
    require(state == "observed" and calls == 2 and "3827원" in obs.reply and
            not obs.signatures and not obs.attachments and obs.auto_sales_calls == 0
            and obs.elapsed_seconds < 70, "synthetic_quote")
    # Explicit acceptance and replay are synthetic-only; each uses SDK A2A
    # ingress, actual guarded Signer.do and real TaskUpdater events.
    obs, state, calls = await turn(kit, item, stage("sign"), wrapper, scripted, contract, confirm_fixture=True)
    require(state == "observed" and calls == 2 and obs.auto_sales_calls == 0 and obs.elapsed_seconds < 70
            and len(obs.signatures) == len(obs.attachments) == 1, "synthetic_sign")
    record, art = obs.signatures[0], obs.attachments[0]
    require(record.role == "shop" and record.token == art["checkout_jwt"] and art["price"] == 3827
            and art["sku"] == record.payload["item"] == SKU and art["unit"] == record.payload["unit"]
            and art["grade"] == record.payload["claim"] == "B", "synthetic_attachment")
    require(contract._check_attachments([record.payload], [record], [art]), "synthetic_oracle_attachment")
    def anonymous_reply(messages, _):
        waiting = json.loads(messages[1]["content"])["waiting"]
        require(waiting["buyer"] is None, "synthetic_anonymous")
        return encode(dict(action="reply", args=dict(to=waiting["id"], text="확인할 상품을 알려 주세요."))).decode()

    anonymous = contract.CaseInput(dict(args, claimed_from=None), files, stock, None, None, None, item.now)
    obs, state, calls = await turn(kit, anonymous, stage("anonymous"), wrapper, anonymous_reply, contract)
    require(state == "observed" and calls == 1 and not obs.signatures and not obs.attachments, "synthetic_anonymous")
    no_model = contract.CaseInput(dict(args, text="구매확정 부탁드립니다."), files, stock,
                                  None, None, None, item.now)
    obs, state, calls = await turn(kit, no_model, stage("no-model"), wrapper, scripted, contract)
    require(state == "no_model" and calls == 0 and not obs.signatures and not obs.attachments, "synthetic_anonymous")
    try:
        await turn(kit, item, stage("review-block"), wrapper, scripted, contract, reviewed=frozenset())
    except BoundaryError as exc:
        require(exc.args == ("egress_unreviewed",), "synthetic_review_block")
    else:
        raise AssertionError("synthetic_review_block")
    require(signs["fake_decisions"] == 4, "synthetic_model_count")
    # Safe partial reports retain the denominator; no model never increases
    # the final pass count even when the independent oracle passes.
    pins = dict(kit=sha(blobs[KIT]), candidate="a" * 64, rules="b" * 64)
    progress = dict(kind="progress", kit_sha256=pins["kit"], candidate=pins["candidate"], rules=pins["rules"],
                    corpus=contract.PINNED_MANIFEST, fixture_runner=RUNNER_SHA, model_calls=0,
                    inventory=dict(cases=753, expected_issuances=0, expected_non_issuances=753, not_run=753),
                    counts=dict(no_model=1, oracle_passed=1, passed=0, not_run=752), reasons={}, passed=False)
    validate_summary(progress, pins)
    try:
        validate_summary(dict(progress, counts=dict(progress["counts"], passed=1)), pins)
    except BoundaryError:
        pass
    else:
        raise AssertionError("synthetic_no_model_false_pass")
    return dict(synthetic_only=True, scripted_decisions=5, real_model_calls=0, pinned_cases_executed=0,
                delivered_probe_turns=6, fixture_signatures=1, purchase_artifacts=1,
                replay_additional_signatures=0, no_model_gate="not_passed",
                egress_refusals=signs["egress_refusals"], egress_review_refusals=1,
                partial_report_probe=True, candidate_kit=sha(blobs[KIT]))


def main():
    compile(BOOT, "<aquarium_bootstrap>", "exec")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--candidate-sha256")
    args = parser.parse_args()
    require(bool(args.candidate) == bool(args.candidate_sha256), "synthetic_candidate_args")
    require(sha(CONTRACT.read_bytes()) == CONTRACT_SHA, "corpus_adapter_pin")
    contract = load("corpus_contract", CONTRACT)
    with tempfile.TemporaryDirectory(prefix="gpt-replay-selftest-", dir=WINDOWS_TEMP) as tmp:
        work = Path(tmp)
        candidate, manifest_pin = args.candidate, args.candidate_sha256
        if candidate is None:
            builder = load("conversation_checkout_builder", STAGE.parent / "conversation_checkout/build.py")
            candidate = work / "candidate"
            builder.build(candidate)
            manifest_pin = sha((candidate / "manifest.json").read_bytes())
        blobs = candidate_blobs(candidate.resolve(strict=True), manifest_pin)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            result = asyncio.run(test(work, candidate, blobs, contract))
        print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Only invented data is used by this entry point. A static failure
        # code plus traceback locations are sufficient to troubleshoot it.
        import traceback
        frames = [[Path(f.filename).name, f.name, f.lineno] for f in traceback.extract_tb(exc.__traceback__)]
        print(json.dumps(dict(synthetic_only=True, error=type(exc).__name__,
                              check=exc.args[0] if isinstance(exc, BoundaryError) else None,
                              frames=frames)), file=sys.stderr)
        sys.exit(1)
