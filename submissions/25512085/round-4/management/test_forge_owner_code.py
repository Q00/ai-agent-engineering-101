import json
from pathlib import Path
import tempfile
import unittest

from forge_owner_code import enroll, matches


class OwnerCodeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve() / "verifier.json"
        self.sample = "fixture-do-not-use-at-runtime"

    def test_hash_only_and_exact_match(self):
        enroll(self.path, self.sample)
        self.assertNotIn(self.sample, self.path.read_text())
        self.assertEqual(set(json.loads(self.path.read_bytes())), {"schema", "salt", "scrypt"})
        self.assertTrue(matches(self.path, self.sample))
        self.assertFalse(matches(self.path, self.sample + "X"))
        self.assertFalse(matches(self.path, None))

    def test_no_overwrite_and_missing_or_invalid_denied(self):
        self.assertFalse(matches(self.path, self.sample))
        enroll(self.path, self.sample)
        with self.assertRaises(FileExistsError):
            enroll(self.path, self.sample + "X")
        self.path.write_text('{"schema":1,"salt":3,"scrypt":false}')
        self.assertFalse(matches(self.path, self.sample))

    def test_short_code_denied(self):
        with self.assertRaises(ValueError):
            enroll(self.path, "123456")
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
