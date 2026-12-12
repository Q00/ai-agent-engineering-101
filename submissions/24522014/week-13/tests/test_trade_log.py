import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import contract  # noqa: E402
import trade_log as tl  # noqa: E402
from trade_log import LogError, TradeLog, load  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = pathlib.Path(folder.name) / "sub" / "t.jsonl"

    def write(self, count=3):
        with TradeLog(self.path) as log:
            for i in range(count):
                log.append("event", "c-1", {"글": i})

    def refused(self, reason, function, *args):
        with self.assertRaises(LogError) as caught:
            function(*args)
        self.assertIn(reason, str(caught.exception))


class LogTest(Base):
    def test_format(self):
        self.write()
        raw = self.path.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertFalse(raw.startswith(bytes([0xEF, 0xBB, 0xBF])))
        self.assertIn("글".encode("utf-8"), raw)
        lines = raw.split(b"\n")
        self.assertEqual(lines.pop(), b"")
        self.assertEqual(json.loads(lines[0])["prev"], "0" * 64)
        self.assertEqual(json.loads(lines[1])["prev"],
                         tl.hashlib.sha256(lines[0]).hexdigest())
        records = load(self.path)
        self.assertEqual([r["seq"] for r in records], [1, 2, 3])
        self.assertEqual(records[2]["data"], {"글": 2})

    def test_missing_and_empty(self):
        self.assertEqual(load(self.path), [])
        self.write(0)
        self.assertFalse(self.path.exists())
        self.path.write_bytes(b"")
        self.assertEqual(load(self.path), [])

    def test_append_only(self):
        self.write()
        first = self.path.read_bytes()
        self.write(1)
        second = self.path.read_bytes()
        self.assertTrue(second.startswith(first))
        self.assertEqual(len(load(self.path)), 4)

    def test_only_append_mode_is_used_for_writing(self):
        modes = []
        real = open

        def spy(path, mode="r", *args, **kwargs):
            modes.append(mode)
            return real(path, mode, *args, **kwargs)
        with mock.patch.object(tl, "open", spy, create=True):
            self.write(2)
            self.write(1)
        self.assertEqual(set(modes), {"rb", "ab"})

    def test_fsync_per_line(self):
        with mock.patch.object(tl.os, "fsync") as fsync:
            self.write(3)
        self.assertEqual(fsync.call_count, 3)

    def test_refused_records_write_nothing(self):
        self.write(1)
        before = self.path.read_bytes()
        with TradeLog(self.path) as log:
            for args, reason in (
                    (("x", "c", {}), "unknown type"),
                    (([], "c", {}), "unknown type"),
                    (("event", "", {}), "contract_id"),
                    (("event", "c", []), "data is not an object"),
                    (("event", "c", {"a": object()}), "as JSON"),
                    (("event", "c", {"a": chr(0xD800)}), "as JSON"),
                    (("event", "c", {"a": 10**5000}), "as JSON")):
                self.refused(reason, log.append, *args)
            self.assertEqual(len(log.records), 1)
        self.assertEqual(self.path.read_bytes(), before)

    def test_closed(self):
        with TradeLog(self.path) as log:
            pass
        self.refused("not open", log.append, "event", "c", {})
        self.refused("not open", TradeLog(self.path).append, "event", "c", {})

    def test_changed_while_open(self):
        with TradeLog(self.path) as log:
            log.append("event", "c", {})
            with open(self.path, "ab") as other:
                other.write(b"x")
            self.refused("changed while", log.append, "event", "c", {})


class BrokenTest(Base):
    def broken(self, raw, reason):
        self.path.write_bytes(raw)
        self.refused(reason, load, self.path)
        self.refused(reason, TradeLog(self.path).__enter__)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertFalse(os.path.exists(str(self.path) + ".lock"))

    def test_cases(self):
        self.write(3)
        raw = self.path.read_bytes()
        a, b, c = raw.split(b"\n")[:3]

        def remake(line, **changes):
            record = json.loads(line)
            for name, value in changes.items():
                if value is None:
                    del record[name]
                else:
                    record[name] = value
            return contract.canonical(record)

        def join(*lines):
            return b"\n".join(lines) + b"\n"
        bom = bytes([0xEF, 0xBB, 0xBF])
        for bad, reason in (
                (raw[:-1], "log line 3: incomplete"),
                (raw[:-20], "log line 3: incomplete"),
                (raw + b"{", "log line 4: incomplete"),
                (join(a, b"{", c), "log line 2: not valid JSON"),
                (join(a, b"", b, c), "log line 2: not valid JSON"),
                (join(a, bytes([0xFF]), c), "log line 2: not valid JSON"),
                (bom + raw, "log line 1: not valid JSON"),
                (join(a, b"[]", c), "log line 2: not an object"),
                (join(a, remake(b, x=1), c), "log line 2: unknown key"),
                (join(a, remake(b, data=None), c), "log line 2: missing key"),
                (join(a, remake(b, contract_id=""), c),
                 "log line 2: contract_id"),
                (join(a, remake(b, seq=3), c), "log line 2: seq"),
                (join(remake(a, seq=True), b, c), "log line 1: seq"),
                (join(a, remake(b, prev="0" * 64), c), "log line 2: prev"),
                (join(remake(a, prev="1" * 64)), "log line 1: prev"),
                (join(a, remake(b, type="x"), c), "log line 2: unknown type"),
                (join(a, remake(b, type=[]), c), "log line 2: unknown type"),
                (join(a, remake(b, data=[1]), c), "log line 2: data"),
                (join(a, remake(b, data={"글": 9}), c), "log line 3: prev"),
                (join(a, c), "log line 2: seq"),
                (join(b, c), "log line 1: seq"),
                (join(a, c, b), "log line 2: seq"),
                (join(a, a, b, c), "log line 2: seq"),
                (join(a + b"\r", b, c), "log line 1: not in canonical"),
                (join(a.replace(b":", b": ", 1)), "log line 1: not in can"),
                (join(a[:-1] + b',"seq":1}'), "log line 1: not in canonical"),
                (join(b"[" * 100000), "log line 1: not valid JSON")):
            with self.subTest(reason=reason, size=len(bad)):
                self.broken(bad, reason)

    def test_last_line_removed_is_not_seen(self):
        # 알려진 한계: 끝의 줄이 통째로 빠진 것은 사슬만으로 알 수 없다
        self.write(3)
        raw = self.path.read_bytes()
        self.path.write_bytes(raw[:raw[:-1].rindex(b"\n") + 1])
        self.assertEqual(len(load(self.path)), 2)


class LockTest(Base):
    def test_second_writer_is_refused(self):
        with TradeLog(self.path) as log:
            self.refused("log is locked", TradeLog(self.path).__enter__)
            log.append("event", "c", {})
            self.assertEqual(
                pathlib.Path(log.lock_path).read_text(), str(os.getpid()))
        self.write(1)
        self.assertEqual(len(load(self.path)), 2)

    def test_released_after_error(self):
        with self.assertRaises(ZeroDivisionError):
            with TradeLog(self.path):
                1 / 0
        self.write(1)

    def test_left_behind_lock(self):
        self.write(1)
        lock = pathlib.Path(str(self.path) + ".lock")
        lock.write_text("99999")
        self.refused("log is locked", TradeLog(self.path).__enter__)
        self.assertEqual(lock.read_text(), "99999")
        lock.unlink()
        self.write(1)
        self.assertEqual(len(load(self.path)), 2)


if __name__ == "__main__":
    unittest.main()
