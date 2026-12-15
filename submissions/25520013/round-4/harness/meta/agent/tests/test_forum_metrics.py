"""Public forum cache and six-hour comparisons without a network call."""

import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cycle
import forum_metrics as forum


def post(id_, ts, role="shop", owner="Lee-sungsoo", text="글", thread=None):
    return {"id": id_, "ts": ts, "role": role, "owner": owner,
            "author": "별칭", "text": text, "thread": thread}


class ForumMetrics(unittest.TestCase):
    def test_cache_bootstraps_across_pages_and_resumes_at_last_id(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "forum.json"
            all_posts = [post(i, 1000 + i) for i in range(3, 360, 2)]
            calls = []

            def fetch(since, limit):
                calls.append((since, limit))
                if since == 0:
                    return all_posts[-limit:]
                return [p for p in all_posts if p["id"] > since][:limit]

            rows = forum.sync(path, 1041, fetch)
            self.assertEqual([p["id"] for p in rows], list(range(41, 360, 2)))
            self.assertGreater(len([call for call in calls if call[1] == forum.LIMIT]), 1)

            all_posts += [post(361, 1361), post(363, 1363)]
            calls.clear()
            rows = forum.sync(path, 1043, fetch)
            self.assertEqual(calls, [(0, 1), (359, forum.LIMIT)])
            self.assertEqual([p["id"] for p in rows], list(range(43, 364, 2)))

            cache = path.read_text()
            all_posts.append(post(365, 1365))

            def interrupted(since, limit):
                if since:
                    raise TimeoutError
                return fetch(since, limit)

            with self.assertRaises(TimeoutError):
                forum.sync(path, 1044, interrupted)
            self.assertEqual(path.read_text(), cache)
            self.assertEqual(forum.sync(path, 1044, fetch)[-1]["id"], 365)
            self.assertEqual(json.loads(path.read_text())["cursor"], 365)

    def test_window_topics_top_five_and_direct_replies(self):
        prefix = "가" * 30
        rows = [
            post(1, 9, text=prefix),
            post(2, 10, text=prefix + " A"),
            post(3, 11, role="buyer", owner=None, text="@Lee-Sungsoo 상등급인데 C등급이라 찜찜, 비싸. 품절"),
            post(4, 12, text=prefix + " B", thread=3),
            post(5, 13, text="답글 중복", thread=3),
            post(6, 14, role="buyer", owner=None, text="lee-sungsoo는 괜찮아요"),
            post(7, 15, role="buyer", owner=None, text="x-lee-sungsoo 비쌈"),
            post(8, 16, role="buyer", owner=None, text="다른 상점은 품절"),
            post(9, 20, role="buyer", owner=None, text="lee-sungsoo 좋다"),
            post(10, 17, role="buyer", owner=None, text="lee-sungsoo 품절"),
            post(11, 18, owner="z-other", thread=10),
        ] + [post(30+i, 19, owner=f"shop-{i}") for i in range(5)]
        result = forum.summarize(rows, 10, 20)
        self.assertEqual(result, {
            "ours": 3, "top": [("lee-sungsoo", 3)] + [(f"shop-{i}", 1) for i in range(4)],
            "mentions": 3, "topics": {"등급": 1, "가격": 1, "품절": 2, "긍정": 1},
            "repeats": 1, "complaints": 2, "replied": 1,
        })

    def test_latest_target_deployment_and_complete_post_deploy_window(self):
        t = 1800000000
        w = forum.WINDOW
        posts = [post(1, t-w), post(2, t-1), post(3, t), post(4, t+w-1), post(5, t+w)]
        deploys = [
            {"version": "v1.62a", "ts": t, "status": "watch", "rebuild": ["card_writer"]},
            {"version": "v1.58b", "ts": t-600, "status": "kept", "rebuild": ["forum_watch"]},
            {"version": "v1.63", "ts": t+30, "status": "kept", "rebuild": ["restock"]},
            {"version": "v1.64", "ts": t+60, "status": "rolled_back", "rebuild": ["forum_post"]},
            {"version": "v1.65", "ts": t+8*w, "status": "watch", "rebuild": ["forum_post"]},
        ]
        with patch.object(forum, "sync", return_value=posts) as sync:
            pending = forum.measure("cache", t+w-1, deploys)
            self.assertIsNone(pending["after"])
            self.assertEqual(pending["deployed_version"], "v1.62a")
            data = forum.measure("cache", t+w, deploys)
            self.assertEqual((data["deployed_at"], data["before"]["ours"], data["after"]["ours"]), (t, 2, 2))
            self.assertEqual((data["previous"]["ours"], data["recent"]["ours"]), (2, 2))
            self.assertIsNone(forum.measure("cache", t+w, [])["deployed_at"])
            forum.measure("cache", t+7*w, deploys)
            sync.assert_called_with("cache", t-w)
            self.assertEqual(forum.measure("cache", t+8*w, deploys)["deployed_version"], "v1.65")

    def test_cycle_saves_forum_metrics_with_the_measurement_snapshot(self):
        now = 1800000000
        deps = [{"version": "v1.62a", "ts": now - forum.WINDOW, "status": "kept", "rebuild": ["forum_watch"]}]
        forum_result = {"as_of": now, "recent": {"ours": 4}}
        measured = SimpleNamespace(returncode=0, stdout=json.dumps({"ts": now}))
        with tempfile.TemporaryDirectory() as directory:
            ctx = Path(directory) / "ctx"
            ctx.mkdir()
            with (
                patch.dict(os.environ, {"R4META_NO_SCORECARD": "1", "R4META_ROOT": ""}),
                patch.object(cycle.subprocess, "run", return_value=measured),
                patch.object(cycle, "rd", return_value=deps),
                patch.object(cycle, "jl", return_value=[]),
                patch.object(forum, "measure", return_value=forum_result) as measure,
            ):
                cycle.measure(directory)
            measure.assert_called_once_with(cycle.A + "/cache/forum.json", now, deps)
            snapshot = json.loads((ctx / "measure.json").read_text())
            self.assertEqual(snapshot["forum"], forum_result)

    def test_connection_failure_is_unavailable(self):
        with patch.object(forum, "sync", side_effect=TimeoutError):
            self.assertEqual(forum.measure("cache", 1800000000, []), {"error": "TimeoutError"})
