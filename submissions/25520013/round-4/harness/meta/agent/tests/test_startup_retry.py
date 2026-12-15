"""Exercise the bounded card-timeout retry without touching a live shop."""
import json
from pathlib import Path
from subprocess import CompletedProcess
import tempfile
import unittest
from unittest.mock import patch

import startup_retry as retry
from tests.watchdog_fixture import load_watchdog


START = "16:05:17 [kit] agent_kit v5.3\n"
CARD_TIMEOUT = (
    '16:05:23 [market] join as shop failed: 400 '
    '{"error":"cannot read an agent card at https://example.invalid/.well-known/agent-card.json (TimeoutError)"}'
)


class StartupRetry(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.meta = self.home / "meta"
        self.meta.mkdir()
        (self.home / "agent").mkdir()
        (self.home / "agent" / "agent.json").write_text('{"goal": "this version"}')
        (self.meta / retry.GENERATION_FILE).write_text("current-launch")
        self.digest = retry.config_digest(self.home)
        self.log = self.home / "run.log"
        self.clock = 0

    def append(self, line):
        with self.log.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")

    def tick(self, seconds):
        self.clock += seconds

    def watch(self, position, *, run=None, alive=None, tick=None, deadline=120):
        with (patch.object(retry.time, "monotonic", side_effect=lambda: self.clock),
              patch.object(retry.time, "sleep", side_effect=tick or self.tick),
              patch.object(retry, "shop_alive", side_effect=alive or (lambda: False)),
              patch.object(retry.subprocess, "run", side_effect=run) as calls):
            retry.watch(self.home, self.meta, "v1.105a", "current-launch",
                        self.digest, deadline, position)
        return calls

    def test_two_retries_are_spaced_and_record_the_new_failure_lines(self):
        position = retry.log_position(self.home)
        self.append(START + CARD_TIMEOUT)
        retry_times = []
        second_failure = CARD_TIMEOUT.replace("16:05:23", "16:05:55")

        def run(command, **kwargs):
            retry_times.append(self.clock)
            self.assertEqual(command, [str(self.home / "ensure.sh")])
            self.assertEqual(kwargs["cwd"], self.home)
            if len(retry_times) == 1:
                self.append(START + second_failure)
            return CompletedProcess(command, 0)

        self.assertEqual(self.watch(position, run=run).call_count, 2)
        self.assertEqual(retry_times, [30, 60])
        records = [json.loads(line) for line in (self.meta / "startup-retry.jsonl").read_text().splitlines()]
        self.assertEqual([row["failure"] for row in records], [CARD_TIMEOUT, second_failure])
        self.assertEqual([row["attempt"] for row in records], [1, 2])
        self.assertTrue(all(row["version"] == "v1.105a" for row in records))

    def test_other_failures_and_prelaunch_or_expired_evidence_do_not_retry(self):
        self.append(START + CARD_TIMEOUT)
        position = retry.log_position(self.home)
        self.append(START + "RuntimeError: cloudflared did not print a trycloudflare URL within 60 s")
        self.assertFalse(self.watch(position).called)
        self.clock = 0
        position = retry.log_position(self.home)

        def at_deadline(seconds):
            self.tick(seconds)
            if self.clock == 120:
                self.append(START + CARD_TIMEOUT)

        self.assertFalse(self.watch(position, tick=at_deadline).called)

    def test_recovery_or_a_new_generation_during_the_delay_stops_retry(self):
        position = retry.log_position(self.home)
        self.append(START + CARD_TIMEOUT)
        self.assertFalse(self.watch(position, alive=lambda: self.clock >= 30).called)
        self.clock = 0

        def supersede(seconds):
            self.tick(seconds)
            (self.meta / retry.GENERATION_FILE).write_text("new-launch")

        self.assertFalse(self.watch(position, tick=supersede).called)

    def test_launch_samples_the_log_before_starting_and_detaches_the_monitor(self):
        self.append("before startup")
        initial = retry.log_position(self.home)

        def start(command, **_kwargs):
            self.append(START + CARD_TIMEOUT)
            return CompletedProcess(command, 0)

        with (patch.object(retry.subprocess, "run", side_effect=start) as starter,
              patch.object(retry.subprocess, "Popen") as process):
            retry.launch(self.home, self.meta, "v1.105a")
        self.assertEqual(starter.call_args.args[0],
                         ["tmux", "new", "-d", "-s", "r4v1", str(self.home / "run.sh")])
        self.assertEqual(tuple(map(int, process.call_args.args[0][-2:])), initial)
        self.assertTrue(process.call_args.kwargs["start_new_session"])

    def test_watchdog_arms_retry_for_the_restored_snapshot(self):
        watchdog = load_watchdog()
        snap = self.meta / "snap" / "v1.104"
        (snap / "tools").mkdir(parents=True)
        (snap / "agent.json").write_text('{"goal": "restored version"}')
        path = self.home / "agent"
        with (patch.multiple(watchdog, HOME=str(self.home), MD=str(self.meta), AG=str(path)),
              patch.object(watchdog.subprocess, "run") as tmux,
              patch.object(watchdog.startup_retry, "launch") as launch):
            watchdog.restart_with(snap)
        self.assertEqual(json.loads((path / "agent.json").read_text())["goal"], "restored version")
        tmux.assert_called_once_with(["tmux", "kill-session", "-t", "r4v1"], capture_output=True)
        launch.assert_called_once_with(str(self.home), str(self.meta), "v1.104")
