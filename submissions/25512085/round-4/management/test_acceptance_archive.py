from contextlib import closing
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import acceptance_archive as storage
from acceptance_archive import Archive, ArchiveError, LateEventError


# 2026-02-01 00:00:00 +09:00. All fixtures are generated here, never read
# from an operational log, runtime configuration, or user data.
FEB = 1_769_871_600
JAN = FEB - 1
MAR = FEB + 28 * 86_400
DATA = {"trial": 3, "label": "모의 시험", "observed": [False, None]}


def ident(i):
    return f"{i:064x}"


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "archive"
        self.jan = self.root / "results" / "2026-01.jsonl"
        self.feb = self.root / "results" / "2026-02.jsonl"
        self.sealed = self.jan.with_suffix(".jsonl.gz")

    def test_canonical_replay_conflicts_and_kst_boundary(self):
        with closing(Archive(self.root)) as a:
            self.assertIs(a.event(ident(1), JAN, DATA), True)
            self.assertIs(a.event(ident(2), FEB, {}), True)
        line = self.jan.read_bytes()
        self.assertIn("모의 시험".encode(), line)
        self.assertNotIn(b"\r", line)
        self.assertEqual(json.loads(line), {"at": JAN, "id": ident(1), "data": DATA})
        self.assertEqual(json.loads(self.feb.read_bytes())["at"], FEB)
        with closing(Archive(self.root)) as a:
            self.assertIs(a.event(ident(1), JAN, dict(reversed(list(DATA.items())))), False)
            with self.assertRaises(ValueError):
                a.event(ident(1), JAN, {})
            with self.assertRaises(ValueError):
                a.event(ident(1), FEB, DATA)
        self.assertEqual(self.jan.read_bytes(), line)

    def test_hex_id_case_does_not_create_another_event(self):
        with closing(Archive(self.root)) as a:
            self.assertTrue(a.event("A" * 64, JAN, DATA))
            self.assertFalse(a.event("A" * 64, JAN, DATA))
            with self.assertRaises(ValueError):
                a.event("a" * 64, JAN, DATA)
        self.assertEqual(self.jan.read_bytes().count(b"\n"), 1)

    def test_rotation_exact_bytes_closed_only_and_late_refusal(self):
        with closing(Archive(self.root)) as a:
            a.event(ident(1), JAN, DATA)
            a.event(ident(2), JAN, {"line": "첫째\n둘째"})
            a.event(ident(3), FEB, {})
            old, current = self.jan.read_bytes(), self.feb.read_bytes()
            a.rotate(JAN)
            self.assertFalse(self.sealed.exists())
            a.rotate(FEB)
        self.assertFalse(self.jan.exists())
        self.assertEqual(self.feb.read_bytes(), current)
        gz = self.sealed.read_bytes()
        self.assertEqual(gz[4:8], b"\0\0\0\0")
        raw = gzip.decompress(gz)
        self.assertEqual(raw, old)
        self.assertEqual(hashlib.sha256(raw).digest(), hashlib.sha256(old).digest())
        self.assertEqual(raw.count(b"\n"), 2)
        with closing(Archive(self.root)) as a:
            with patch.object(Archive, "_measure", side_effect=AssertionError("unexpected historical read")):
                a.rotate(JAN)  # cutoff does not retreat
                a.rotate(FEB)
                self.assertIs(a.event(ident(1), JAN, DATA), False)
            with self.assertRaises(LateEventError):
                a.event(ident(4), JAN, DATA)
            with self.assertRaises(LateEventError):
                a.event(ident(4), 0, DATA)  # even a previously empty month
            with self.assertRaises(ValueError):
                a.event(ident(1), JAN, {})
            a.rotate(MAR)
        self.assertEqual(self.sealed.read_bytes(), gz)
        self.assertEqual(gzip.decompress(self.feb.with_suffix(".jsonl.gz").read_bytes()), current)

    def test_blob_is_once_and_verifies_existing(self):
        fixture = b"synthetic artifact\n"
        with closing(Archive(self.root)) as a:
            sha = a.blob(fixture)
            self.assertEqual(sha, hashlib.sha256(fixture).hexdigest())
            self.assertEqual(a.blob(b""), hashlib.sha256(b"").hexdigest())
        with closing(Archive(self.root)) as a:
            self.assertEqual(a.blob(fixture), sha)
            self.assertEqual(a.blob(b""), hashlib.sha256(b"").hexdigest())
            path = self.root / "objects" / sha
            self.assertEqual(path.read_bytes(), fixture)
            self.assertEqual(len(list(path.parent.iterdir())), 2)
            path.write_bytes(b"X" + fixture[1:])
            with self.assertRaises(ArchiveError):
                a.blob(fixture)

    def test_torn_event_and_abrupt_process_exit(self):
        script = """
import os
from pathlib import Path
import sys
import acceptance_archive as storage

original = storage._write_tail
def crash(path, offset, tail):
    if path.suffix == ".jsonl":
        original(path, offset, tail[:len(tail) // 2])
        os._exit(47)
    original(path, offset, tail)

a = storage.Archive(Path(sys.argv[1]))
a.event("1" * 64, int(sys.argv[2]), {"trial": 1})
storage._write_tail = crash
a.event("2" * 64, int(sys.argv[2]), {"trial": 2})
"""
        # Preserve interpreter/OS basics but do not pass any operational
        # environment to the fixture process.
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        child = subprocess.run(
            [sys.executable, "-E", "-B", "-c", script, str(self.root), str(JAN)],
            cwd=Path(storage.__file__).parent, env=env, timeout=20, capture_output=True,
        )
        self.assertEqual(child.returncode, 47, child.stderr.decode(errors="replace"))
        self.assertFalse(self.jan.read_bytes().endswith(b"\n"))
        with closing(Archive(self.root)) as a:
            self.assertFalse(a.event("2" * 64, JAN, {"trial": 2}))
            self.assertEqual([json.loads(line)["data"] for line in self.jan.read_bytes().splitlines()],
                             [{"trial": 1}, {"trial": 2}])
        with closing(Archive(self.root)) as a:
            self.assertFalse(a.event("2" * 64, JAN, {"trial": 2}))

    def test_nonmatching_torn_tail_fails_closed(self):
        write = storage._write_tail

        def crash(path, offset, tail):
            if path == self.jan:
                write(path, offset, b"x")
                raise OSError("synthetic interruption")
            write(path, offset, tail)

        with closing(Archive(self.root)) as a:
            with patch.object(storage, "_write_tail", crash), self.assertRaises(OSError):
                a.event(ident(1), JAN, DATA)
        with self.assertRaises(ArchiveError):
            Archive(self.root)
        self.assertEqual(self.jan.read_bytes(), b"x")

    def test_full_event_tail_before_index_commit_is_not_duplicated(self):
        write = storage._write_tail

        def crash(path, offset, tail):
            write(path, offset, tail)
            if path == self.jan:
                raise OSError("synthetic interruption")

        with closing(Archive(self.root)) as a:
            with patch.object(storage, "_write_tail", crash), self.assertRaises(OSError):
                a.event(ident(1), JAN, DATA)
        complete = self.jan.read_bytes()
        with closing(Archive(self.root)) as a:
            self.assertFalse(a.event(ident(1), JAN, DATA))
        self.assertEqual(self.jan.read_bytes(), complete)

    def test_blob_torn_stage_then_publish_before_index(self):
        write = storage._write_tail
        publish = storage._publish
        fixture = b"generated opaque test bytes"
        sha = hashlib.sha256(fixture).hexdigest()
        stage = self.root / "objects" / ".blob.tmp"
        final = stage.with_name(sha)

        def torn(path, offset, tail):
            write(path, offset, tail[:3])
            raise OSError("synthetic interruption during stage")

        def published(src, dst):
            publish(src, dst)
            raise OSError("synthetic interruption after publish")

        with closing(Archive(self.root)) as a:
            with patch.object(storage, "_write_tail", torn), self.assertRaises(OSError):
                a.blob(fixture)
        self.assertEqual(stage.read_bytes(), fixture[:3])
        with closing(Archive(self.root)) as a:
            with self.assertRaises(ArchiveError):
                a.blob(b"other fixture")
            with patch.object(storage, "_publish", published), self.assertRaises(OSError):
                a.blob(fixture)
        self.assertFalse(stage.exists())
        self.assertEqual(final.read_bytes(), fixture)
        with closing(Archive(self.root)) as a:
            self.assertEqual(a.blob(fixture), sha)
        self.assertEqual(list(final.parent.iterdir()), [final])

    def test_rotation_crash_leaves_source_then_recovers(self):
        publish = storage._publish

        def crash(src, dst):
            publish(src, dst)
            if dst == self.sealed:
                raise OSError("synthetic interruption after gzip publish")

        with closing(Archive(self.root)) as a:
            a.event(ident(1), JAN, DATA)
            source = self.jan.read_bytes()
            with patch.object(storage, "_publish", crash), self.assertRaises(OSError):
                a.rotate(FEB)
        gz = self.sealed.read_bytes()
        self.assertEqual(gzip.decompress(gz), source)
        self.assertEqual(self.jan.read_bytes(), source)
        with closing(Archive(self.root)) as a:
            self.assertFalse(a.event(ident(1), JAN, DATA))
            with self.assertRaises(LateEventError):
                a.event(ident(2), JAN, DATA)
            a.rotate(FEB)
        self.assertFalse(self.jan.exists())
        self.assertEqual(self.sealed.read_bytes(), gz)

    def test_rotation_discards_only_its_incomplete_scratch(self):
        def crash(source, gz, chunk_size):
            gz.write(source.read(7))
            raise OSError("synthetic interruption during compression")

        scratch = self.root / "results" / ".rotate.tmp"
        with closing(Archive(self.root)) as a:
            a.event(ident(1), JAN, DATA)
            original = self.jan.read_bytes()
            with patch.object(storage.shutil, "copyfileobj", crash), self.assertRaises(OSError):
                a.rotate(FEB)
        self.assertTrue(scratch.exists())
        self.assertEqual(self.jan.read_bytes(), original)
        self.assertFalse(self.sealed.exists())
        with closing(Archive(self.root)) as a:
            a.rotate(FEB)
        self.assertFalse(scratch.exists())
        self.assertFalse(self.jan.exists())
        self.assertEqual(gzip.decompress(self.sealed.read_bytes()), original)

    def test_rotation_crash_after_source_remove_before_index(self):
        target = self.jan
        unlink = Path.unlink

        def crash(path, *args, **kwargs):
            result = unlink(path, *args, **kwargs)
            if path == target or path.name == ".retired-2026-01.tmp":
                raise OSError("synthetic interruption after retiring source")
            return result

        with closing(Archive(self.root)) as a:
            a.event(ident(1), JAN, DATA)
            source = self.jan.read_bytes()
            with patch.object(Path, "unlink", crash), self.assertRaises(OSError):
                a.rotate(FEB)
        self.assertFalse(self.jan.exists())
        with closing(Archive(self.root)) as a:
            a.rotate(FEB)
            self.assertFalse(a.event(ident(1), JAN, DATA))
        self.assertEqual(gzip.decompress(self.sealed.read_bytes()), source)

    def test_rotation_never_unlinks_on_mismatch(self):
        with closing(Archive(self.root)) as a:
            a.event(ident(1), JAN, {"trial": 2})
            source = self.jan.read_bytes().replace(b'"trial":2', b'"trial":4')
            self.jan.write_bytes(source)
            with self.assertRaises(ArchiveError):
                a.rotate(FEB)
        self.assertEqual(self.jan.read_bytes(), source)
        self.assertFalse(self.sealed.exists())

    def test_rotation_rejects_bad_published_gzip(self):
        publish = storage._publish

        def bad_gzip(src, dst):
            publish(src, dst)
            dst.write_bytes(b"not a gzip stream".ljust(30, b"!"))

        with closing(Archive(self.root)) as a:
            a.event(ident(1), JAN, DATA)
            source = self.jan.read_bytes()
            with patch.object(storage, "_publish", bad_gzip), self.assertRaises(ArchiveError):
                a.rotate(FEB)
        self.assertEqual(self.jan.read_bytes(), source)
        self.assertTrue(self.sealed.exists())  # conflicting evidence kept
        with closing(Archive(self.root)) as a:
            with self.assertRaises(ArchiveError):
                a.rotate(FEB)

    def test_bounds_and_formats(self):
        with closing(Archive(self.root)) as a:
            for ident_, at, data in (
                ("../result", JAN, DATA), (ident(1), -1, DATA), (ident(1), True, DATA),
                (ident(1), JAN, {"float": float("nan")}), (ident(1), JAN, {7: "key"}),
                (ident(1), JAN, {"large": "한" * storage.MAX_EVENT_BYTES}),
                (ident(1), JAN, {"nest": [[[[[[[[[[[[[[[[[[[[[[[[[]]]]]]]]]]]]]]]]]]]]]]]]]}),
                (ident(1), JAN, None),
            ):
                with self.subTest(at=at, case=type(data).__name__), self.assertRaises(ValueError):
                    a.event(ident_, at, data)
            with patch.object(storage, "MAX_BLOB_BYTES", 2), self.assertRaises(ValueError):
                a.blob(b"three")
            with patch.object(storage, "MAX_MONTH_BYTES", 1), self.assertRaises(ArchiveError):
                a.event(ident(1), JAN, DATA)
            with patch.object(storage, "MIN_FREE_BYTES", 2**80), self.assertRaises(ArchiveError):
                a.event(ident(1), JAN, DATA)
            self.assertFalse(self.jan.exists())
            self.assertTrue(a.event(ident(1), JAN, DATA))
            with patch.object(storage, "MAX_EVENTS", 1), self.assertRaises(ArchiveError):
                a.event(ident(2), JAN, DATA)
            with patch.object(storage, "MAX_MONTHS", 1), self.assertRaises(ArchiveError):
                a.event(ident(2), FEB, DATA)
            with patch.object(storage, "MAX_RESULT_BYTES", 1), self.assertRaises(ArchiveError):
                a.event(ident(2), JAN, DATA)
            a.blob(b"one")
            with patch.object(storage, "MAX_OBJECT_BYTES", 3), self.assertRaises(ArchiveError):
                a.blob(b"two")
            with patch.object(storage, "MAX_OBJECTS", 1), self.assertRaises(ArchiveError):
                a.blob(b"two")

    def test_unindexed_history_is_not_replaced(self):
        with closing(Archive(self.root)) as a:
            a.event(ident(1), JAN, DATA)
        old = self.jan.read_bytes()
        (self.root / storage.DB_NAME).unlink()
        with self.assertRaises(ArchiveError):
            Archive(self.root)
        self.assertEqual(self.jan.read_bytes(), old)
        self.assertFalse((self.root / storage.DB_NAME).exists())

    def test_index_does_not_keep_committed_result_payload(self):
        message = "generated archive test marker." * 300
        with closing(Archive(self.root)) as a:
            a.event(ident(1), JAN, {"sample": message})
        self.assertIn(message.encode(), self.jan.read_bytes())
        self.assertNotIn(b"generated archive test marker.", (self.root / storage.DB_NAME).read_bytes())


if __name__ == "__main__":
    unittest.main()
