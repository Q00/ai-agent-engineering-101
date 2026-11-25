"""Pure temporary-spool tests; no real handler, privileges, secrets or evaluator.

Only this process monkeypatches the private POSIX adapters. On Windows, adapt
the reported UID/GID and modes and mock flock/dir fsync; all artifact contents
and atomic replacements use real files. Production has no test env overrides.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import acceptance_nomination as n


# This synthetic baseline is just parsed. It has no real files, endpoints,
# imports or credentials, and no candidate/test program is executed.
BASE = b"""\
def model(value):
    return value

def run(args, kit):
    reserved = {"qty": 3}
    if args.get("qty") is not None:
        return kit.review(model(args["qty"]))
    return {"state": "completed", "reply": "synthetic"}
"""

HOOK_BASE = b"""\
def run(args, kit):
    reserved, us, now = {}, [], 0
    try:
        with open("reserved_units.json", "w", encoding="utf-8") as handle:
            json.dump(reserved, handle, ensure_ascii=False)
    except Exception:
        return {"reply": "synthetic fixture error", "state": "input_required"}
    def ok():
        reply, data = "", {}
        return {"reply": reply, "data": data, "state": "completed"}
    return ok()
"""
HOOK_WRITE = HOOK_BASE[HOOK_BASE.index(b"    try:"):HOOK_BASE.index(b"    def ok():")]
HOOK_RETRY = (b"    prior_response = review_retry(args, reserved, us, now)\n"
              b"    if isinstance(prior_response, dict):\n"
              b"        return prior_response\n")
HOOK_RESPONSE = b'{"reply": reply, "data": data, "state": "completed"}'
HOOK_HELPERS = b"""
def review_retry(args, reserved, units, now):
    test_data = {"qty": 0}
    for entry in units[:4]:
        if isinstance(entry, dict):
            test_data["qty"] = entry.get("qty")
    return None

def review_remember(args, reserved, response, now):
    scratch = dict()
    scratch["receipt"] = response.get("data")
    reserved.pop("replay", None)
"""


def hook_candidate():
    return (HOOK_BASE.replace(b"    def ok():", HOOK_RETRY + b"    def ok():")
            .replace(b"        return " + HOOK_RESPONSE,
                     b"        review_remember(args, reserved, " + HOOK_RESPONSE + b", now)\n"
                     + b"".join(b"    " + line for line in HOOK_WRITE.splitlines(keepends=True))
                     + b"        return " + HOOK_RESPONSE)
            + HOOK_HELPERS)


def candidate(number):
    return BASE.replace(
        b'    if args.get("qty") is not None:',
        f'    if (args.get("qty") is not None) and (reserved["qty"] >= {number}):'.encode(),
    )


class NominationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name).resolve()
        self.root = self.parent / "intake"
        self.root.mkdir()
        self.jobs = self.root / "jobs"
        self.jobs.mkdir()
        self.objects = self.root / "objects"
        self.objects.mkdir()
        (self.root / "baseline.py").write_bytes(BASE)
        self.current = self.root / "current"
        self.overrides = {}
        self.writer_lock = Lock()
        self.pin = n._sha(BASE)
        for name, value in (
            ("SOURCE", self.pin),
            ("_parents", lambda root: [self.parent]),
            ("_lstat", self.fake_lstat),
            ("_file_stat", lambda fd, path: self.fake_stat(path, os.fstat(fd))),
            ("_open_read", self.read_open),
            ("_seal", lambda fd: None),
            ("_writer", self.writer),
            ("_sync_dir", lambda path: None),
        ):
            p = patch.object(n, name, value)
            p.start()
            self.addCleanup(p.stop)

    def fake_stat(self, path, real):
        kind = stat.S_IFMT(real.st_mode)
        if kind == stat.S_IFDIR:
            mode, group = (0o755, 0) if path == self.parent else (0o750, 1002)
        else:
            mode, group = (0o600 if path.name == ".stage" else 0o440), 1002
        fields = dict(st_mode=kind | mode, st_uid=0, st_gid=group,
                      st_nlink=real.st_nlink, st_size=real.st_size)
        fields.update(self.overrides.get(path, {}))
        return SimpleNamespace(**fields)

    def fake_lstat(self, path):
        return self.fake_stat(path, path.lstat())

    @staticmethod
    def read_open(path):
        if path.is_symlink():
            raise OSError("test adapter rejects symlink")
        return os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))

    @contextmanager
    def writer(self, root):
        with self.writer_lock:
            yield

    def register(self, raw, expect="legacy", **overrides):
        return n._register(raw, **dict(
            dict(source=self.pin, candidate=n._sha(raw), expect=expect, root=self.root, now=100),
            **overrides,
        ))

    def job_path(self, raw):
        return self.jobs / (n._sha(raw) + ".json")

    def object_path(self, raw):
        return self.objects / (n._sha(raw) + ".py")

    def test_empty_then_verified_exact_receipt(self):
        self.assertIsNone(n.active(self.root))
        self.assertIsNone(n.active(self.parent / "absent"))
        raw = candidate(1)
        receipt = self.register(raw)
        self.assertEqual(receipt, n.active(self.root))
        self.assertEqual(set(receipt), {"id", "source", "candidate", "registered", "version"})
        self.assertEqual(receipt["source"], self.pin)
        self.assertEqual(receipt["candidate"], n._sha(raw))
        self.assertEqual(receipt["registered"], 100)
        self.assertEqual(receipt["version"], 11)
        self.assertEqual(n.source_bytes(receipt, self.root), raw)
        identity = n._sha(n._canonical(dict(source=self.pin, candidate=n._sha(raw), registered=100,
                                             version=11, previous="legacy")))
        self.assertEqual(receipt["id"], identity)

    def test_cas_and_replays_never_replace_immutable_artifacts(self):
        a, b, c = (candidate(i) for i in (1, 2, 3))
        first = self.register(a)
        with self.assertRaisesRegex(n.NominationError, "generation changed"):
            self.register(b)
        self.assertFalse(self.object_path(b).exists())
        with patch.object(n, "_publish", side_effect=AssertionError("replay writes")):
            self.assertEqual(self.register(a, now=101), first)
        second = self.register(b, first["id"], now=102)
        with patch.object(n, "_publish", side_effect=AssertionError("replay writes")):
            self.assertEqual(self.register(a, first["id"], now=103), second)
            self.assertEqual(self.register(b, now=103), second)
        with self.assertRaisesRegex(n.NominationError, "generation changed"):
            self.register(c, first["id"])
        self.assertEqual(n.source_bytes(first, self.root), a)
        self.assertEqual(n.active(self.root), second)
        self.assertEqual(len(list(self.jobs.iterdir())), 2)
        self.assertEqual(len(list(self.objects.iterdir())), 2)

    def test_two_distinct_registrations_same_generation_only_one_wins(self):
        def attempt(raw):
            try:
                return self.register(raw)
            except n.NominationError as exc:
                self.assertIn("generation changed", str(exc))
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, [candidate(1), candidate(2)]))
        self.assertEqual([result for result in results if result], [n.active(self.root)])
        self.assertEqual(len(list(self.jobs.iterdir())), 1)

    def test_recover_object_published_before_job(self):
        publish = n._publish
        raw = candidate(1)

        def crash(root, dest, data, replace=False):
            if dest == self.job_path(raw):
                raise OSError("synthetic interruption before job")
            publish(root, dest, data, replace)

        with patch.object(n, "_publish", crash), self.assertRaises(OSError):
            self.register(raw)
        self.assertEqual(self.object_path(raw).read_bytes(), raw)
        self.assertFalse(self.job_path(raw).exists())
        self.assertIsNone(n.active(self.root))
        self.assertEqual(self.register(raw, now=101)["registered"], 101)

    def test_recover_job_published_before_current_with_same_generation(self):
        publish = n._publish
        raw = candidate(1)

        def crash(root, dest, data, replace=False):
            if dest == self.current:
                raise OSError("synthetic interruption before pointer")
            publish(root, dest, data, replace)

        with patch.object(n, "_publish", crash), self.assertRaises(OSError):
            self.register(raw)
        before = self.job_path(raw).read_bytes()
        self.assertIsNone(n.active(self.root))
        with self.assertRaisesRegex(n.NominationError, "generation changed"):
            self.register(raw, "0" * 64)
        receipt = self.register(raw, now=103)
        self.assertEqual(receipt["registered"], 100)
        self.assertEqual(self.job_path(raw).read_bytes(), before)
        self.assertEqual(n.active(self.root), receipt)

    def test_interrupted_job_does_not_replace_winner(self):
        publish = n._publish
        raw = candidate(1)

        def crash(root, dest, data, replace=False):
            if dest == self.current:
                raise OSError("synthetic interruption before pointer")
            publish(root, dest, data, replace)

        with patch.object(n, "_publish", crash), self.assertRaises(OSError):
            self.register(raw)
        winner = self.register(candidate(2), now=101)
        self.assertEqual(self.register(raw, now=102), winner)
        self.assertEqual(n.active(self.root), winner)
        self.assertTrue(self.job_path(raw).exists())

    def test_replay_after_current_published_before_receipt(self):
        publish = n._publish
        raw = candidate(1)

        def crash(root, dest, data, replace=False):
            publish(root, dest, data, replace)
            if dest == self.current:
                raise OSError("synthetic interruption before receipt")

        with patch.object(n, "_publish", crash), self.assertRaises(OSError):
            self.register(raw)
        active = n.active(self.root)
        with patch.object(n, "_publish", side_effect=AssertionError("replay writes")):
            self.assertEqual(self.register(raw, now=101), active)
        self.assertEqual(active["registered"], 100)

    def test_permissions_fail_closed(self):
        raw = candidate(1)
        self.register(raw)
        for path, attrs in (
            (self.parent, {"st_mode": stat.S_IFDIR | 0o775}),
            (self.parent, {"st_mode": stat.S_IFLNK | 0o755}),
            (self.root, {"st_gid": 1003}),
            (self.jobs, {"st_uid": 1001}),
            (self.objects, {"st_mode": stat.S_IFDIR | 0o770}),
            (self.current, {"st_mode": stat.S_IFREG | 0o640}),
            (self.job_path(raw), {"st_nlink": 2}),
            (self.object_path(raw), {"st_gid": 1003}),
            (self.object_path(raw), {"st_mode": stat.S_IFIFO | 0o440}),
            (self.root / "baseline.py", {"st_mode": stat.S_IFREG | 0o644}),
        ):
            with self.subTest(path=path.name, attrs=attrs), patch.dict(self.overrides, {path: attrs}):
                with self.assertRaises(n.NominationError):
                    n.active(self.root)

    def test_candidate_hash_rechecked_by_both_readers(self):
        raw = candidate(1)
        receipt = self.register(raw)
        self.object_path(raw).write_bytes(candidate(2))
        with self.assertRaisesRegex(n.NominationError, "reviewed hash"):
            n.active(self.root)
        with self.assertRaisesRegex(n.NominationError, "reviewed hash"):
            n.source_bytes(receipt, self.root)

    def test_scope_reasserted_even_if_root_seals_an_old_valid_receipt(self):
        raw = BASE + b"\ndef unrelated():\n    return None\n"
        # Simulate a seal from an older/broken writer; do not execute it.
        with patch.object(n, "_scope", lambda base, raw: None):
            receipt = self.register(raw)
        with self.assertRaisesRegex(n.NominationError, "module"):
            n.source_bytes(receipt, self.root)

    def test_manifest_never_accepts_results_or_fabricated_receipts(self):
        raw = candidate(1)
        receipt = self.register(raw)
        with self.assertRaises(n.NominationError):
            n.source_bytes(dict(receipt, result="pass"), self.root)
        with self.assertRaises(n.NominationError):
            n.source_bytes(dict(receipt, registered=101), self.root)
        self.current.write_bytes(n._canonical(dict(receipt, result="pass")))
        with self.assertRaises(n.NominationError):
            n.active(self.root)
        self.current.write_bytes(n._canonical(receipt))
        path = self.job_path(raw)
        original = path.read_bytes()
        path.write_bytes(original.replace(b'"registered":100', b'"registered":101'))
        with self.assertRaisesRegex(n.NominationError, "digest"):
            n.active(self.root)
        path.write_bytes(original.replace(b'"registered":100', b'"registered":100,"registered":100'))
        with self.assertRaisesRegex(n.NominationError, "noncanonical"):
            n.active(self.root)

    def test_rejects_changed_imports_tool_calls_or_test_specific_names(self):
        for raw in (
            b"import math\n" + candidate(1),
            BASE.replace(b"kit.review", b"kit.another"),
            BASE.replace(b"model(args", b"model(kit, args"),
            BASE.replace(b'args.get("qty")', b'kit.testing'),
            BASE.replace(b'args.get("qty")', b'args.get("synthetic_case")'),
            candidate(1).replace(b'reserved["qty"] >= 1', b'args.get("task_id") == "fixture-label"'),
            BASE.replace(b"return kit.review", b"return"),
            BASE.replace(b"def run(args, kit)", b"def run(args, kit, extra=None)"),
            b"# coding: latin-1\n" + candidate(1),
            BASE + b"# Cosmetic-only change\n",
        ):
            with self.subTest(raw=raw[:45]), self.assertRaises(n.NominationError):
                self.register(raw)
        self.assertIsNone(n.active(self.root))
        self.assertEqual(list(self.objects.iterdir()), [])

    def test_pure_early_reply_is_allowed(self):
        raw = BASE.replace(
            b'    reserved = {"qty": 3}',
            b'    if args.get("qty") == 1:\n'
            b'        return {"state": "completed", "reply": "synthetic guard"}\n'
            b'    reserved = {"qty": 3}',
        )
        self.assertEqual(n.source_bytes(self.register(raw), self.root), raw)

    def test_byte_and_spool_limits_and_pins(self):
        a, b = (candidate(i) for i in (1, 2))
        for options in ({"expect": "../legacy"}, {"source": "0" * 64}, {"candidate": "0" * 64}):
            with self.subTest(options=options), self.assertRaises(n.NominationError):
                # Keep override dict separate from the helper's expected generation parameter.
                n._register(a, **{**dict(source=self.pin, candidate=n._sha(a), expect="legacy",
                                         root=self.root, now=100), **options})
        with self.assertRaises(n.NominationError):
            self.register(b"x" * (n.MAX_SOURCE_BYTES + 1))
        first = self.register(a)
        with patch.object(n, "MAX_JOBS", 1):
            self.assertEqual(self.register(a), first)
            with self.assertRaisesRegex(n.NominationError, "spool is full"):
                self.register(b, first["id"])
        self.assertFalse(self.object_path(b).exists())

    def test_uninstalled_cli_refuses_before_reading_any_candidate(self):
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        for flags in (["-B"], ["-I", "-B", "-S"]):
            child = subprocess.run([sys.executable, *flags, n.__file__], input=b"",
                                   env=env, timeout=20, capture_output=True)
            self.assertNotEqual(child.returncode, 0)
            self.assertIn(b"only the installed root-owned register.py", child.stderr)


class HookScopeTests(unittest.TestCase):
    # Structural only: these dummy hooks are never executed and provide no
    # usable replay or amendment algorithm.
    def test_exact_hook_abi_accepts_synthetic_scaffold(self):
        n._scope(HOOK_BASE, hook_candidate())

    def test_completed_return_directly_in_run_is_also_supported(self):
        helper_body = b"    def ok():\n        return None\n"
        tail = b"    reply, data = '', {}\n    return " + HOOK_RESPONSE + b"\n"
        base = HOOK_BASE[:HOOK_BASE.index(b"    def ok():")] + helper_body + tail
        raw = (base.replace(helper_body, HOOK_RETRY + helper_body)
               .replace(b"    return " + HOOK_RESPONSE,
                        b"    review_remember(args, reserved, " + HOOK_RESPONSE + b", now)\n"
                        + HOOK_WRITE + b"    return " + HOOK_RESPONSE)
               + HOOK_HELPERS)
        n._scope(base, raw)

    def test_exact_scaffold_and_single_write_are_required(self):
        raw = hook_candidate()
        for changed in (
            raw.replace(b'reserved_units.json', b'other.json'),
            raw.replace(b'json.dump(reserved, handle, ensure_ascii=False)',
                        b'json.dump({}, handle, ensure_ascii=False)'),
            raw.replace(b"synthetic fixture error", b"changed error reply", 1),
            raw.replace(b"synthetic fixture error", b"changed error reply").replace(
                b"changed error reply", b"synthetic fixture error", 1),
            raw.replace(HOOK_RETRY, b""),
            raw.replace(HOOK_RETRY, HOOK_RETRY + HOOK_RETRY),
            raw.replace(b"        return " + HOOK_RESPONSE,
                        b"".join(b"    " + line for line in HOOK_WRITE.splitlines(keepends=True))
                        + b"        return " + HOOK_RESPONSE),
            raw.replace(b"    def ok():", b"    def other():"),
            raw.replace(b"        review_remember(", b"        return\n        review_remember("),
            raw.replace(b"        return " + HOOK_RESPONSE, b"        return None"),
            raw.replace(b"    return ok()", b"    if True:\n        return ok()"),
            raw.replace(b"def review_retry(args, reserved, units, now):",
                        b"def review_retry(args, reserved, units, now=None):"),
        ):
            self.assertNotEqual(changed, raw, "negative fixture must actually change the source")
            with self.subTest(changed=changed[:70]), self.assertRaises(n.NominationError):
                n._scope(HOOK_BASE, changed)
        with self.assertRaisesRegex(n.NominationError, "one ok marker and one reservations write"):
            n._scope(HOOK_BASE.replace(HOOK_WRITE, HOOK_WRITE * 2), raw)
        with self.assertRaisesRegex(n.NominationError, "one completed reply/data return"):
            n._scope(HOOK_BASE.replace(b"    return ok()", b"    return " + HOOK_RESPONSE), raw)

    def test_hook_language_refuses_scope_or_unbounded_constructs(self):
        raw = hook_candidate()
        for stmt in (
            b"    import math",
            b"    return review_retry(args, reserved, units, now)",
            b"    while True: pass",
            b"    for x in units: pass",
            b"    for x in units[:65]: pass",
            b"    for x in units[:2]:\n        for y in units[:2]: pass",
            b"    for key, item in reserved.items(): pass",
            b"    return args.get('fixture-label')",
            b"    global scratch",
            b"    scratch = reserved",
            b"    reserved['receipt'] = reserved",
            b"    response['reply'] = ''",
            b"    scratch = args.get('data')",
            b"    scratch = dict(open('reserved_units.json'))",
            b"    scratch = dict(kit.review(args))",
        ):
            with self.subTest(stmt=stmt), self.assertRaises(n.NominationError):
                n._scope(HOOK_BASE, raw.replace(b"    scratch = dict()", stmt))


if __name__ == "__main__":
    unittest.main()
