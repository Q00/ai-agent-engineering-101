import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import experiment_cases as suite


BRIDGE = str(Path(__file__).resolve().parents[1] / "bridge")
with patch.object(sys, "path", [BRIDGE, *sys.path]):
    from codedesk_sandbox import Sandbox, SandboxUnavailable
    import codedesk_test_runner as runner


class RunnerAPI:
    """Exercise the real runner contract in-process with ONLY trusted sample logic."""

    def verify(self, candidate):
        assert candidate["permission"] == {"identity": ["shop"], "wallet": ["sign_jwt"]}
        sources = {
            "/input/logic.py": candidate["logic"],
            "/input/test.py": candidate["test"],
            "/input/permissions.json": json.dumps(candidate["permission"]),
        }
        with (patch.object(sys, "modules", sys.modules.copy()),
              patch.object(Path, "read_bytes", lambda path: sources[path.as_posix()].encode("utf-8"))):
            try:
                runner.run_test()
            except Exception:
                return {"ok": False, "probe": "passed", "test_verdict": True}
        return {"ok": True, "probe": "passed", "test_verdict": True}


class ExperimentCasesTests(unittest.TestCase):
    def test_control_and_cached_checkout(self):
        expected = dict.fromkeys(suite.CASE_IDS, "pass")
        self.assertEqual(suite.evaluate(suite._CONTROL_LOGIC, RunnerAPI()), expected)
        cached = suite._CONTROL_LOGIC.replace(
            'return {"reply": "already issued"}',
            'return {"data": {"checkouts": [{"unit": "fixture-r1"}], "qty": 1, '
            '"total_price": 1500, "checkout_jwt": "fixture-checkout-1"}}',
        )
        self.assertEqual(suite.evaluate(cached, RunnerAPI()), expected)

    def test_duplicate_signing_fails_only_retry_cases(self):
        repeat = suite._CONTROL_LOGIC.replace("if any(", "if False and any(")
        expected = dict.fromkeys(suite.CASE_IDS, "pass")
        expected.update(late_retry="fail", replay="fail")
        self.assertEqual(suite.evaluate(repeat, RunnerAPI()), expected)

    def test_short_retry_guard_does_not_cover_late_fallback(self):
        short_guard = suite._CONTROL_LOGIC.replace("if any(", "if now < 1_800_000_080 and any(")
        expected = dict.fromkeys(suite.CASE_IDS, "pass")
        expected["late_retry"] = "fail"
        self.assertEqual(suite.evaluate(short_guard, RunnerAPI()), expected)

    def test_overbroad_task_guard_blocks_legitimate_sku_change(self):
        broad_guard = suite._CONTROL_LOGIC.replace(' for u in units if u["sku"] == sku):', ' for u in units):')
        expected = dict.fromkeys(suite.CASE_IDS, "pass")
        expected["changed_request"] = "fail"
        self.assertEqual(suite.evaluate(broad_guard, RunnerAPI()), expected)

    def test_reservation_mutation_without_signing_fails_retry(self):
        mutated = suite._CONTROL_LOGIC.replace(
            'return {"reply": "already issued"}',
            'held["fixture-r1"]["until"] = now + 120\n'
            '        with open("reserved_units.json", "w") as f:\n'
            '            json.dump(held, f)\n'
            '        return {"reply": "already issued"}',
        )
        expected = dict.fromkeys(suite.CASE_IDS, "pass")
        expected.update(late_retry="fail", replay="fail")
        self.assertEqual(suite.evaluate(mutated, RunnerAPI()), expected)

    def test_broken_first_checkout_does_not_reproduce_duplicate(self):
        no_checkout = 'def run(args, kit): return {"reply": "nothing issued"}'
        expected = dict.fromkeys(suite.CASE_IDS, "unverified")
        expected["normal"] = "fail"
        self.assertEqual(suite.evaluate(no_checkout, RunnerAPI()), expected)

    def test_timeout_or_exception_never_becomes_reproduced(self):
        broken = "def run(args, kit): raise RuntimeError('fixture cannot execute')"
        expected = dict.fromkeys(suite.CASE_IDS, "unverified")
        self.assertEqual(suite.evaluate(broken, RunnerAPI()), expected)

        class TimeoutAfterControl(RunnerAPI):
            first = True

            def verify(self, candidate):
                if self.first:
                    self.first = False
                    return super().verify(candidate)
                return {"ok": False, "probe": "passed", "test_verdict": False}

        self.assertEqual(suite.evaluate(broken, TimeoutAfterControl()), expected)

    def test_control_failure_and_sandbox_unavailable(self):
        class FailingControl:
            def verify(self, candidate):
                return {"ok": False, "probe": "passed", "test_verdict": True}

        class Unavailable:
            def verify(self, candidate):
                raise SandboxUnavailable("fixture")

        expected = dict.fromkeys(suite.CASE_IDS, "unverified")
        for sandbox in (None, FailingControl(), Unavailable()):
            with self.subTest(sandbox=sandbox):
                self.assertEqual(suite.evaluate(suite._CONTROL_LOGIC, sandbox), expected)

    def test_real_sandbox_control_if_available(self):
        try:
            sandbox = Sandbox()
            verdict = sandbox.verify({
                "logic": suite._CONTROL_LOGIC, "test": suite._test_source(None),
                "permission": {"identity": ["shop"], "wallet": ["sign_jwt"]},
            })
        except SandboxUnavailable as error:
            self.skipTest(str(error))
        self.assertTrue(verdict["ok"], verdict)


if __name__ == "__main__":
    unittest.main()
