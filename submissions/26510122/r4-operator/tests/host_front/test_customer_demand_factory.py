"""Isolated SDK adapter contract, with synthetic SDK transport and no real keys."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
from time import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/r4_operator_host"))
import customer_demand_factory as factory
from customer_demand_host import collect_once


class FactoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.operator = Path(tmp.name) / "r4-operator"
        self.root = Path(tmp.name) / "round-4"
        self.folder = self.root / "tools/customer_demand"
        self.folder.mkdir(parents=True)
        self.bundle = self.operator / "deploy/customer_demand_native_v2"
        self.bundle.mkdir(parents=True)
        self.permission = {"write": [factory.DATABASE], "pay_limit": 0, "timeout": 8}
        self.create_tool()
        (self.root / ".kit").mkdir()
        self.token = self.root / ".kit/worker-token"
        self.token.write_text("synthetic-classroom-credential")
        self.token.chmod(0o600)
        self.model_contexts = []
        self.toolbox_contexts = []
        self.native_calls = []
        self.model_calls = []
        now = int(time())
        self.native_summary = {"status":"ok", "summary":{
            "schema":"r4-customer-demand-summary.v1","round":4,"observed_at":now,"valid_until":now+120,
            "unique_people":None,"windows":{name:{"request_events":0,"distinct_questions":0,"outcomes":{},
                                                  "top_products":[]} for name in ("1h","6h","24h")},
            "trial_terms":[],
        }}
        self.official = self.synthetic_sdk()
        plug = patch.object(factory, "_official", return_value=self.official)
        plug.start()
        self.addCleanup(plug.stop)

    def create_tool(self):
        native = {"logic.py": b"synthetic test fixture",
                  "test.py": b"synthetic test fixture",
                  "permission.yml": json.dumps({"permission": self.permission}).encode()}
        pins = {name: sha256(raw).hexdigest() for name, raw in native.items()}
        native["forge.json"] = json.dumps({"tool": factory.TOOL, "version": 2, "sha256": pins}).encode()
        for name, raw in native.items():
            (self.folder / name).write_bytes(raw)
        manifest = {"schema": "r4-native-bundle.v1", "tool": factory.TOOL, "version": 2, "genuine_forge": True,
                    "files": {name: sha256(raw).hexdigest() for name, raw in native.items()}}
        raw = json.dumps(manifest).encode()
        (self.bundle / "MANIFEST.json").write_bytes(raw)
        self.manifest_sha256 = sha256(raw).hexdigest()

    def synthetic_sdk(self):
        case = self

        class Model:
            def __init__(self, agent, market, ctx):
                case.model_contexts.append(ctx)
                self.base, self.ctx = market + "/llm/v1", ctx

            def complete(self, messages, **options):
                case.model_calls.append((messages, options))
                return "synthetic-model-result"

        class Toolbox:
            def __init__(self, root, ctx):
                case.toolbox_contexts.append(ctx)
                self.tools = {factory.TOOL: {"dir": case.folder, "version": 2, "perm": case.permission}}

            def run(self, tool, mode, args, *, d):
                self.assert_contract(tool, mode, d)
                case.native_calls.append(args)
                return {"ok": True, "result": case.native_summary if args["op"] == "summary" else {"status": "recorded"}}

            def assert_contract(self, tool, mode, directory):
                case.assertEqual((tool, mode, directory), (factory.TOOL, "call", case.folder))

        return SimpleNamespace(Model=Model, Toolbox=Toolbox, WORLD="SYNTHETIC SDK WORLD",
                               forge_runner=SimpleNamespace(parse_permission=json.loads))

    def test_separate_native_credentials_and_summary_transport(self):
        model, recorder = factory.build(self.operator, manifest_sha256=self.manifest_sha256)
        self.assertEqual(self.model_contexts[0]["tokens"], {"shop": "synthetic-classroom-credential"})
        self.assertEqual(self.toolbox_contexts[0]["tokens"], {})
        self.assertEqual(self.toolbox_contexts[0]["addresses"], {})
        self.assertIsInstance(self.toolbox_contexts[0]["signer"], factory.NoWallet)
        messages = [{"role": "system", "content": "bounded schema"}, {"role": "user", "content": "synthetic example"}]
        self.assertEqual(model.complete(messages, timeout=20), "synthetic-model-result")
        self.assertTrue(self.model_calls[0][0][0]["content"].startswith("SYNTHETIC SDK WORLD"))
        self.assertEqual(messages[0]["content"], "bounded schema")
        self.assertEqual(recorder({"op": "record"}), {"status": "recorded"})
        self.assertEqual(recorder.publish_summary(), "published")
        path = self.root / "host_inputs/customer-demand-summary.json"
        self.assertEqual(json.loads(path.read_bytes()), self.native_summary["summary"])
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual([call["op"] for call in self.native_calls], ["record", "summary"])

    def test_one_cycle_publishes_summary_without_inference_when_no_events(self):
        model, recorder = factory.build(self.operator, manifest_sha256=self.manifest_sha256)
        state = self.operator / "runtime/collector"
        summary = collect_once(self.operator, state, reader=lambda op: ([], {}, {}, set(), {}),
                               model=model, recorder=recorder, publish_summary=recorder.publish_summary)
        self.assertEqual(summary["model_calls"], 0)
        self.assertEqual(self.model_calls, [])
        self.assertEqual(summary["summary_status"], "published")
        self.assertEqual(self.native_calls, [{"op": "summary"}])

    def test_openai_path_does_not_read_classroom_credential_or_grant_native_tokens(self):
        self.token.unlink()
        credential_dir = self.operator / "runtime/credentials"
        credential_dir.mkdir(mode=0o700, parents=True)
        config = credential_dir / "customer-demand-model.json"
        config.write_text(json.dumps({"provider":"openai","model":"gpt-6-luna"}))
        config.chmod(0o600)
        key = credential_dir / "openai.env"
        key.write_text("OPENAI_API_KEY=synthetic-openai-credential")
        key.chmod(0o600)
        model, recorder = factory.build(self.operator, manifest_sha256=self.manifest_sha256)
        self.assertEqual(model.provider, "openai")
        self.assertEqual(model.model, "gpt-6-luna")
        self.assertEqual(self.model_contexts, [])
        self.assertEqual(recorder.box.tools[factory.TOOL]["perm"], self.permission)
        self.assertEqual(self.toolbox_contexts[0]["tokens"], {})
        self.assertEqual(self.toolbox_contexts[0]["addresses"], {})
        config.write_text("null")
        with self.assertRaisesRegex(ValueError, "configuration"):
            factory.build(self.operator, manifest_sha256=self.manifest_sha256)
        self.assertEqual(self.model_contexts, [])

    def test_manifest_pin_mismatch_is_rejected_before_sdk(self):
        with self.assertRaisesRegex(ValueError, "manifest pin mismatch"):
            factory.build(self.operator, manifest_sha256="0" * 64)
        self.assertEqual(self.toolbox_contexts, [])
        self.assertEqual(self.model_contexts, [])

    def test_unverified_native_bytes_fail_before_model_or_toolbox(self):
        (self.folder / "logic.py").write_bytes(b"tampered fixture")
        with self.assertRaisesRegex(ValueError, "source changed"):
            factory.build(self.operator, manifest_sha256=self.manifest_sha256)
        self.assertEqual(self.model_contexts, [])
        self.assertEqual(self.toolbox_contexts, [])

    def test_even_pinned_native_permissions_cannot_grant_network_or_wallet(self):
        for capability in ("wallet", "network"):
            with self.subTest(capability=capability):
                self.permission[capability] = ["unapproved"]
                self.create_tool()
                with self.assertRaisesRegex(ValueError, "unexpected demand recorder capabilities"):
                    factory.build(self.operator, manifest_sha256=self.manifest_sha256)
                del self.permission[capability]
        self.assertEqual(self.model_contexts, [])
        self.assertEqual(self.toolbox_contexts, [])

    def test_missing_manifest_and_private_mode_fail_closed(self):
        path = self.bundle / "MANIFEST.json"
        saved = path.read_bytes()
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            factory.build(self.operator, manifest_sha256=self.manifest_sha256)
        path.write_bytes(saved)
        self.token.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "unprotected demand dependency"):
            factory.build(self.operator, manifest_sha256=self.manifest_sha256)
        self.assertEqual(self.model_contexts, [])

    def test_expired_native_summary_never_publishes(self):
        _, recorder = factory.build(self.operator, manifest_sha256=self.manifest_sha256)
        self.native_summary["summary"]["valid_until"] = self.native_summary["summary"]["observed_at"]
        with self.assertRaisesRegex(ValueError, "summary unavailable"):
            recorder.publish_summary()
        self.assertFalse((self.root / "host_inputs/customer-demand-summary.json").exists())

    def test_private_fields_never_reach_published_summary(self):
        _, recorder = factory.build(self.operator, manifest_sha256=self.manifest_sha256)
        self.native_summary["summary"]["windows"]["1h"]["top_products"] = [{"source_text": "fixture only"}]
        with self.assertRaisesRegex(ValueError, "private data"):
            recorder.publish_summary()
        self.assertFalse((self.root / "host_inputs/customer-demand-summary.json").exists())

    def test_runtime_drift_or_unavailable_summary_never_publishes(self):
        _, recorder = factory.build(self.operator, manifest_sha256=self.manifest_sha256)
        self.native_summary = {"status": "storage_unavailable"}
        with self.assertRaisesRegex(ValueError, "summary unavailable"):
            recorder.publish_summary()
        self.assertFalse((self.root / "host_inputs/customer-demand-summary.json").exists())
        (self.folder / "test.py").write_bytes(b"bad post-load drift")
        with self.assertRaisesRegex(ValueError, "source changed"):
            recorder({"op": "record"})
        self.assertEqual(self.native_calls, [{"op": "summary"}])


if __name__ == "__main__":
    unittest.main()
