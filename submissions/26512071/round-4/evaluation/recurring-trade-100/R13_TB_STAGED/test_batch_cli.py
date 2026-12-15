"""Tests for batch_cli.py — CLI read-only probes."""
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT)]

import batch_cli as cli  # noqa: E402


class TestCmdCheck(unittest.TestCase):
    def test_check_returns_dict(self):
        result = cli.cmd_check()
        self.assertIsInstance(result, dict)
        self.assertIn('db_status', result)
        self.assertIn('demand', result)
        self.assertIn('price_readiness', result)

    def test_db_status_present(self):
        result = cli.cmd_check()
        db = result['db_status']
        self.assertIn('ok', db)


class TestCmdFacts(unittest.TestCase):
    def test_facts_returns_dict(self):
        result = cli.cmd_facts()
        self.assertIsInstance(result, dict)
        self.assertIn('db', result)
        self.assertIn('demand', result)
        self.assertIn('known_ready_skus', result)
        self.assertEqual(result['known_ready_skus'], ['Ge7c7a1f6', 'Gee21123c', 'Gfb75cab6', 'G02f9f99c'])


class TestCmdStatus(unittest.TestCase):
    def test_status_returns_dict(self):
        result = cli.cmd_status()
        self.assertIsInstance(result, dict)
        self.assertIn('ok', result)


class TestCmdExecuteFailClosed(unittest.TestCase):
    def test_execute_fails_closed(self):
        result = cli.cmd_execute()
        self.assertFalse(result['executed'])
        self.assertEqual(result['reason'], 'fail_closed_no_parent_approval')
        self.assertIn('parent_approval', result['gates'])


class TestCliSyntax(unittest.TestCase):
    def test_compiles(self):
        result = subprocess.run(
            [sys.executable, '-m', 'py_compile', str(HERE / 'batch_cli.py')],
            capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class TestCaptureSyntax(unittest.TestCase):
    def test_compiles(self):
        result = subprocess.run(
            [sys.executable, '-m', 'py_compile', str(HERE / 'batch_capture.py')],
            capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class TestCliHelp(unittest.TestCase):
    def test_help(self):
        result = subprocess.run(
            [sys.executable, str(HERE / 'batch_cli.py'), '--help'],
            capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn('--check', result.stdout)
        self.assertIn('--facts', result.stdout)
        self.assertIn('--status', result.stdout)
        self.assertIn('--request', result.stdout)
        self.assertIn('--capture', result.stdout)
        self.assertIn('--execute', result.stdout)


if __name__ == '__main__':
    unittest.main()
