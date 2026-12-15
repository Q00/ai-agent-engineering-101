import unittest

from launch_codedesk import NEW_ENTRY, OLD_ENTRY, route_launcher


class LauncherTests(unittest.TestCase):
    def test_only_entry_point_changes(self):
        source = (
            'export EXAMPLE="not-a-real-credential"\n'
            'cd "$HOME/round4-work"\n'
            'while true; do\n'
            '  "$HOME/venv/bin/python" ' + OLD_ENTRY +
            ' run --dir submissions/25512085/round-4 --app 8800\n'
            '  sleep 10\n'
            'done\n'
        )
        result = route_launcher(source)
        self.assertEqual(result.replace(NEW_ENTRY, OLD_ENTRY), source)
        self.assertIn("while true", result)
        self.assertNotIn(OLD_ENTRY, result)

    def test_missing_or_duplicate_entry_fails_closed(self):
        for source in ["echo no", OLD_ENTRY + "\n" + OLD_ENTRY, OLD_ENTRY + "\x00"]:
            with self.subTest(source=repr(source)):
                with self.assertRaises(ValueError):
                    route_launcher(source)


if __name__ == "__main__":
    unittest.main()
