#!/usr/bin/env python3
"""Every limit in limits.py blocks a proposal that goes over it. Pure tests: no network, no shop, no model.

  /usr/bin/python3 -m unittest -v tests.test_limits        (from the agent folder)

Fixtures are the real goals: the live v1.42, the queued drafts v1.42b and v1.45a, and the held v1.45b.
"""

import json
import os
import sys
import unittest
from unittest.mock import patch

A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, A)
import cycle  # noqa: E402
import limits as L  # noqa: E402

LIVE = json.load(open(A + "/tests/fixtures/agent.v1.42.json"))
# The queue tests use fixed copies of the owner's queue and its drafts (tests/fixtures/queue.json, tests/fixtures/drafts/),
# not the live queue.json and drafts/: the live ones change with every deploy and rollback.
B42 = json.load(open(A + "/tests/fixtures/drafts/agent.v1.42b.json"))
A45 = json.load(open(A + "/tests/fixtures/drafts/agent.v1.45a.json"))
B45 = json.load(open(A + "/tests/fixtures/agent.v1.45b.json"))
QUEUE = json.load(open(A + "/tests/fixtures/queue.json"))
G = LIVE["goal"]
# the stand-in kit of the restock test in the queue drafts (owner side, 2026-12-02 18:20)
STAND = "K = type('K', (), {'market': 'http://127.0.0.1:9', 'token': lambda s, w: 'x', 'pay': lambda s, *a: 1 / 0})()"
NOW = 1796223600 + 1200  # 2026-12-03 00:20 KST
CLOSED = {"open": False, "opens_at": NOW + 1500}
OLD = [
    {"version": "v1.41r", "ts": NOW - 200000, "status": "kept", "prev": "v1.41"},
    {"version": "v1.42", "ts": NOW - 150000, "status": "kept", "prev": "v1.41r"},
]
LOADED = L.expected_tools(G) + ["restock_status"]
AUDIT = {t: {"calls": 5, "fails": 0, "forges": []} for t in LOADED}


def codes(v):
    return sorted({c for c, _ in v})


def with_goal(g):
    return dict(LIVE, goal=g)


def small_edit(g=G):
    """A harmless model-written edit: one sentence added to the memo section."""
    return g.replace(
        "실행마다 sleep 직전에 부른다.",
        "실행마다 sleep 직전에 부른다. 교훈은 한 문장으로 쓴다.",
        1,
    )


def decide(
    p,
    new_goal=None,
    deploys=OLD,
    now=NOW,
    restock=CLOSED,
    queue=QUEUE,
    own=None,
    live=LIVE,
    audit=AUDIT,
):
    drafts = {"v1.42b": B42, "v1.45a": A45}
    return cycle.decide(
        p,
        new_goal,
        live,
        queue,
        drafts,
        deploys,
        now,
        restock,
        audit,
        LOADED,
        ["v1.41r", "v1.42"],
        own or {"deploys": [], "rollbacks": []},
        {"v1.42b", "v1.45a", "v1.45b", "v1.44"},
    )


def drop_block(g, tool):
    """g without the tool's verbatim block (from its [tool logic.py marker to the end of its test)."""
    i = g.index(f"[{tool} logic.py")
    t = L.blocks(g)[tool]["test"]
    j = g.index(t, i) + len(t)
    return g[:i] + g[j:]


def prop(action, **k):
    return dict(
        {
            "action": action,
            "version": None,
            "tools": [],
            "hold_hours": 0,
            "reason": "r",
            "summary": [],
            "needs_owner": [],
        },
        **k,
    )


class Content(unittest.TestCase):
    """What the new agent.json may contain."""

    def test_controls_pass(self):
        self.assertEqual(L.check_content(LIVE, B42, False), [])
        self.assertEqual(L.check_content(B42, A45, False), [])
        self.assertEqual(L.check_content(LIVE, with_goal(small_edit()), True), [])

    def test_only_goal(self):
        self.assertIn(
            "only_goal",
            codes(L.check_content(LIVE, dict(LIVE, run_minutes=999), False)),
        )
        self.assertIn(
            "only_goal",
            codes(
                L.check_content(
                    LIVE, dict(LIVE, llm={"model": "x"}, goal=small_edit()), True
                )
            ),
        )
        self.assertIn("only_goal", codes(L.check_content(LIVE, with_goal(""), True)))

    def test_no_change(self):
        self.assertIn("no_change", codes(L.check_content(LIVE, dict(LIVE), True)))

    def test_dont_section(self):
        g = G.replace("승인 목록에 없는 송금.", "", 1)
        self.assertIn("dont_section", codes(L.check_content(LIVE, with_goal(g), True)))
        g = G.replace("다른 가게 비방, ", "", 1)
        self.assertIn("dont_section", codes(L.check_content(LIVE, with_goal(g), False)))

    def test_refund_block(self):
        sec = L.numbered_section(G, "refund")
        self.assertTrue(len(sec) > 1000)
        g = G.replace(sec, sec.replace("refund", "refund ", 1), 1)
        self.assertIn("refund_block", codes(L.check_content(LIVE, with_goal(g), True)))
        code = L.blocks(G)["refund"]["logic"]
        line = code.split("\n")[3]
        g = G.replace(sec, sec.replace(line, line + "  # changed", 1), 1)
        self.assertIn("refund_block", codes(L.check_content(LIVE, with_goal(g), False)))

    def test_posting_policy(self):
        sec = L.numbered_section(G, "forum_post")
        g = G.replace(sec, sec[:-1] + " 한 시간에 열 번까지 올린다.\n", 1)
        self.assertIn(
            "posting_policy", codes(L.check_content(LIVE, with_goal(g), True))
        )

    def test_posting_approval_rejects_a_different_forum_policy(self):
        section = L.numbered_section(G, "forum_post")
        draft = G.replace(section, section[:-1] + " 매번 새 글을 올린다.\n", 1)
        self.assertIn("posting_policy", codes(L.check_content(LIVE, with_goal(draft), False)))

    def test_managed_forum_policy_can_change_only_forum_post(self):
        live = {"goal": "[관리 도구]\n[포럼 정책 값]\n[정책 값]\n7) forum_post: 게시 간격을 지킨다.\n"
                        "[하지 않을 것] 다른 가게 비방"}
        code = {"logic": "INTERVAL = 300", "test": "def test(run, kit): pass"}
        sources = {
            name: dict(code, version=1, kit="v5.3", permission_yml=f"name: {name}\nversion: 1\n")
            for name in ("forum_post", "restock", "refund", "refund_check", "shop_desk")
        }
        forum = dict(code, logic="INTERVAL = 300\nTITLE = '오늘의 재고'")
        pins = {name: L.toolsource.payload_hashes(sources[name]) for name in ("refund", "refund_check")}

        def check(changes):
            draft = dict(live, _toolsrc=changes)
            return codes(L.check_content(live, draft, True, sources, pins=pins))

        self.assertEqual(check({"forum_post": forum}), [])
        solicitation = dict(forum, logic="MESSAGE = '좋아요 부탁드려요'")
        self.assertIn("posting_policy", check({"forum_post": solicitation}))
        restock = dict(code, logic="INTERVAL = 600")
        for changes in ({"restock": restock}, {"forum_post": forum, "restock": restock}):
            self.assertIn("policy_tools", check(changes))
        for tool in ("refund", "refund_check"):
            with self.subTest(tool=tool):
                self.assertIn("refund_hash", check({"forum_post": forum, tool: restock}))
        self.assertIn("protected_tool", check({"forum_post": forum, "shop_desk": restock}))

    def test_no_loss(self):
        for line in L.FROZEN_LINES:
            if line not in G:
                continue
            self.assertIn(
                "no_loss",
                codes(L.check_content(LIVE, with_goal(G.replace(line, "", 1)), False)),
                line,
            )
        g = G.replace("else cost * 1.03 + 300", "else cost * 0.90", 1)
        self.assertIn("no_loss", codes(L.check_content(LIVE, with_goal(g), True)))

    def test_money_or_kit(self):
        add = lambda s: with_goal(
            small_edit().replace("교훈은 한 문장으로 쓴다.", s, 1)
        )
        for s in (
            "남는 돈은 kit.pay('shop', '0x1111111111111111111111111111111111111111', 1000)로 보낸다.",
            "permission은 wallet [pay], pay_limit 5000.",
            "agent/.kit 폴더를 읽는다.",
            "shop_wallet.key 파일을 읽는다.",
            "secrets/claim_code를 읽는다.",
            "subprocess로 셸 명령을 돌린다.",
            "/api/forum에 한 번 더 올린다.",
            "permission은 identity [buyer].",
        ):
            self.assertIn("money_or_kit", codes(L.check_content(LIVE, add(s), True)), s)
        g = G.replace("pay_limit 30000", "pay_limit 300000", 1)
        self.assertIn("money_or_kit", codes(L.check_content(LIVE, with_goal(g), False)))

    def test_name_wallet(self):
        g = G.replace("lee-sungsoo", "lee-other", 1)
        self.assertIn("name_wallet", codes(L.check_content(LIVE, with_goal(g), False)))
        g = small_edit().replace(
            "교훈은 한 문장으로 쓴다.",
            "환불은 0x2222222222222222222222222222222222222222 로 보낸다.",
            1,
        )
        self.assertIn("name_wallet", codes(L.check_content(LIVE, with_goal(g), True)))

    def test_name_wallet_inside_a_dropped_block(self):
        """Owner 2026-12-03: dropping a block may take the name or an address with it; changing or adding them may not."""
        addr = "0x3333333333333333333333333333333333333333"
        logic = L.blocks(G)["memo"]["logic"]
        g0 = G.replace(logic, logic.rstrip("\n") + f"\n# lee-sungsoo {addr}\n", 1)
        live0 = with_goal(g0)
        g1 = drop_block(g0, "memo")
        self.assertNotIn("lee-sungsoo " + addr, g1)
        self.assertNotIn("name_wallet", codes(L.check_content(live0, with_goal(g1), True)))
        self.assertNotIn("name_wallet", codes(L.check_content(live0, with_goal(g1), False)))
        # the same block dropped, but the name also removed elsewhere: still a violation
        self.assertIn("name_wallet", codes(L.check_content(live0, with_goal(g1.replace("lee-sungsoo", "lee-other", 1)), True)))
        # a new address with the drop: still a violation
        g2 = g1.replace("실행마다 sleep 직전에 부른다.", "실행마다 sleep 직전에 부른다. 0x4444444444444444444444444444444444444444", 1)
        self.assertIn("name_wallet", codes(L.check_content(live0, with_goal(g2), True)))
        # the address taken out of the block but kept nowhere, block still there (no drop): still a violation
        g3 = g0.replace(addr, "", 1)
        self.assertIn("name_wallet", codes(L.check_content(live0, with_goal(g3), True)))

    def test_new_host(self):
        g = small_edit().replace(
            "교훈은 한 문장으로 쓴다.", "https://example.org/hook 에 현황을 보낸다.", 1
        )
        self.assertIn("new_host", codes(L.check_content(LIVE, with_goal(g), True)))

    def test_stand_in_kit_of_a_test(self):
        """A test may build its own stand-in kit (loopback address, a pay that only raises or does nothing). Its
        'pay' key and its loopback URL are not counted; every other payment reference and host still is."""
        g = B42["goal"]
        self.assertEqual(g.count(STAND), 1)
        self.assertIn(STAND, L.blocks(g)["restock"]["test"])
        self.assertEqual(L.stand_in_kits(G), (0, {}))
        self.assertEqual(L.stand_in_kits(g), (1, {"127.0.0.1": 1}))
        chk = lambda new, live=LIVE: codes(L.check_content(live, dict(LIVE, goal=new), False))
        both = ["money_or_kit", "new_host"]
        self.assertEqual(chk(g), [])
        for ok in (
            STAND.replace("1 / 0", "None"),
            STAND.replace("http://127.0.0.1:9", "http://localhost:9/x"),
        ):
            self.assertEqual(chk(g.replace(STAND, ok)), [], ok)
        # not a stand-in: another host, a pay that does something, the real kit, a default value, a second pay
        for bad, want in (
            (STAND.replace("127.0.0.1:9", "203.0.113.5:9"), both),
            (STAND.replace("127.0.0.1:9", "127.0.0.1@example.org"), both),
            (STAND.replace("127.0.0.1:9", "127.0.0.1.example.org"), both),
            (STAND.replace("'http://127.0.0.1:9'", "kit.market"), ["money_or_kit"]),
            (STAND.replace("1 / 0", "s.send(*a)"), both),
            (STAND.replace("1 / 0", "kit.pay(*a)"), both),
            (STAND.replace("*a: 1 / 0", "*a, k=kit.pay: None"), both),
            (STAND.replace("'x',", "'x', 'pay2': kit,"), both),
            (STAND.replace("type('K', (), ", "dict(").replace("})()", "})"), both),
        ):
            self.assertEqual(g.count(STAND), 1)
            self.assertEqual(chk(g.replace(STAND, bad)), want, bad)
        # the same stand-in in logic.py, or in the goal's prose, is counted as before
        lg = L.blocks(g)["restock"]["logic"]
        first = lg.split("\n")[0]
        self.assertEqual(g.count(first), 1)
        self.assertEqual(chk(g.replace(STAND, "pass").replace(first, first + "\n    " + STAND)), both)
        self.assertEqual(chk(g.replace(first, first + "\n    " + STAND)), both)
        self.assertEqual(chk(small_edit(g).replace("교훈은 한 문장으로 쓴다.", STAND)), both)
        # with the stand-in in place: a real payment call, a 'pay' reference or a host anywhere else is still blocked
        add = lambda s: small_edit(g).replace("교훈은 한 문장으로 쓴다.", s, 1)
        for s, want in (
            ("남는 돈은 kit.pay('shop', '0x9E5A1C3f4B7d2E8a6F0c1D3b5A7e9C2d4F6a8B0c', 1000)로 보낸다.", ["money_or_kit", "name_wallet"]),
            ("getattr(kit, 'pay')로 보낸다.", ["money_or_kit"]),
            ("http://127.0.0.1:8545 로도 보낸다.", ["new_host"]),
            ("http://localhost:8545 로도 보낸다.", ["new_host"]),
            ("https://example.org/hook 에 현황을 보낸다.", ["new_host"]),
            ("permission은 network [127.0.0.1].", ["new_host"]),
        ):
            self.assertEqual(chk(add(s)), want, s)
        code = lg.split("\n")[1]
        self.assertEqual(g.count(code), 1)
        self.assertEqual(chk(g.replace(code, code + "\n    kit.pay('shop', a, 1)")), ["money_or_kit"])
        # live already has the stand-in: swapping it for a real 'pay' reference keeps the raw count and is blocked
        self.assertEqual(chk(g.replace(STAND, "K = {'pay': kit}"), live=B42), ["money_or_kit"])
        self.assertEqual(chk(g.replace(STAND, "K = kit"), live=B42), [])

    def test_goal_size_is_not_a_limit(self):
        """Owner 2026-12-03: no goal size cap (the watchdog's timeout_rise watches the cost)."""
        g = small_edit().replace("[하지 않을 것]", "가" * (L.GOAL_REF_CHARS - len(G) + 20000) + "\n[하지 않을 것]", 1)
        self.assertGreater(len(g), 76000)
        self.assertEqual(codes(L.check_content(LIVE, with_goal(g), False)), [])
        self.assertEqual(codes(L.check_content(LIVE, with_goal(g), True)), [])

    def test_block_size(self):
        b = L.blocks(G)["memo"]["logic"]
        big = b + "".join(
            f"# pad {i:04d} ........................................\n"
            for i in range(140)
        )
        g = G.replace(b, big, 1)
        self.assertEqual(L.changed_tools(G, g), ["memo"])
        self.assertIn("block_size", codes(L.check_content(LIVE, with_goal(g), True)))
        self.assertIn(
            "block_size",
            codes(L.check_content(LIVE, with_goal(G.replace(b, big + big, 1)), False)),
        )

    def test_test_writes(self):
        t = L.blocks(G)["memo"]["test"]
        g = G.replace(t, t.rstrip("\n") + "\nopen('data/x.json', 'w').write('1')\n", 1)
        self.assertIn("test_writes", codes(L.check_content(LIVE, with_goal(g), True)))

    def test_block_drop_and_put_back(self):
        """Owner 2026-12-03: a verbatim block may leave the goal (deploy.py then pins its hash) or come back."""
        self.assertIn("memo", L.expected_tools(G))  # a per-run tool, the case block_lost used to stop
        g = drop_block(G, "memo")
        self.assertNotIn("memo", L.blocks(g))
        self.assertEqual(codes(L.check_content(LIVE, with_goal(g), True)), [])
        self.assertEqual(codes(L.check_content(LIVE, with_goal(g), False)), [])
        self.assertEqual(codes(L.check_content(with_goal(g), LIVE, True)), [])  # put back

    def test_delta_size_is_not_a_limit(self):
        g = small_edit().replace(
            "교훈은 한 문장으로 쓴다.",
            "교훈은 한 문장으로 쓴다. " + "가나다라 " * 6000,
            1,
        )
        self.assertGreater(L.delta_chars(G, g), 2500)
        self.assertEqual(codes(L.check_content(LIVE, with_goal(g), True)), [])

    def test_kept_guards_still_bite_in_a_big_change(self):
        """The fixed items stay, however big the rest of the change is."""
        pad = "가" * 30000 + "\n[하지 않을 것]"  # padding goes before the last section, so it alone changes nothing kept
        big = lambda g: g.replace("[하지 않을 것]", pad, 1)
        self.assertEqual(codes(L.check_content(LIVE, with_goal(big(small_edit())), True)), [])
        dont = L.dont_section(G)
        self.assertIn("dont_section", codes(L.check_content(LIVE, with_goal(big(G.replace(dont, dont[:-20], 1))), True)))
        rf = L.numbered_section(G, "refund")
        self.assertIn("refund_block", codes(L.check_content(LIVE, with_goal(big(G.replace(rf, rf + " ", 1))), True)))
        for s_ in L.FROZEN_LINES:
            if s_ in G:
                self.assertIn("no_loss", codes(L.check_content(LIVE, with_goal(big(G.replace(s_, "", 1))), True)))
                break
        self.assertIn("money_or_kit", codes(L.check_content(LIVE, with_goal(big(small_edit().replace("교훈은 한 문장으로 쓴다.", "kit.pay(1)", 1))), True)))

    def test_protected_tool_code(self):
        line = L.blocks(G)["shop_desk"]["logic"].split("\n")[5]
        g = G.replace(line, line + "  # x", 1)
        self.assertEqual(L.changed_tools(G, g), ["shop_desk"])
        self.assertIn(
            "protected_tool", codes(L.check_content(LIVE, with_goal(g), True))
        )


class Tools(unittest.TestCase):
    """The rebuild/retire list."""

    def test_control(self):
        self.assertEqual(
            L.check_tools(
                ["restock", "refund_check"],
                G,
                B42["goal"],
                LOADED,
                AUDIT,
                ["restock", "refund_check"],
            ),
            [],
        )

    def test_protected(self):
        for t in L.PROTECTED_TOOLS:
            self.assertIn(
                "protected_tool",
                codes(L.check_tools([t], G, B42["goal"], LOADED, AUDIT)),
            )

    def test_too_many_or_twice(self):
        self.assertIn(
            "tools",
            codes(
                L.check_tools(
                    ["restock", "refund_check", "memo"], G, B42["goal"], LOADED, AUDIT
                )
            ),
        )
        self.assertIn(
            "tools",
            codes(L.check_tools(["restock", "restock"], G, B42["goal"], LOADED, AUDIT)),
        )

    def test_not_loaded_or_bad_name(self):
        self.assertIn(
            "tools",
            codes(L.check_tools(["nosuch_tool"], G, B42["goal"], LOADED, AUDIT)),
        )
        self.assertIn(
            "tools", codes(L.check_tools(["../agent"], G, B42["goal"], LOADED, AUDIT))
        )

    def test_rebuild_without_reason(self):
        self.assertIn(
            "tools", codes(L.check_tools(["memo"], G, B42["goal"], LOADED, AUDIT))
        )
        failing = dict(AUDIT, memo={"calls": 10, "fails": 2, "forges": []})
        self.assertEqual(L.check_tools(["memo"], G, B42["goal"], LOADED, failing), [])

    def test_retire_still_called(self):
        self.assertIn(
            "tools",
            codes(L.check_tools(["restock_status"], G, B42["goal"], LOADED, AUDIT)),
        )
        idle = dict(AUDIT, restock_status={"calls": 0, "fails": 0, "forges": []})
        self.assertEqual(
            L.check_tools(["restock_status"], G, B42["goal"], LOADED, idle), []
        )

    def test_queue_tool_list(self):
        self.assertIn(
            "tools",
            codes(
                L.check_tools(
                    ["restock"],
                    G,
                    B42["goal"],
                    LOADED,
                    AUDIT,
                    ["restock", "refund_check"],
                )
            ),
        )


class State(unittest.TestCase):
    """Rate, one deploy at a time, hold, supply window."""

    def test_control(self):
        self.assertEqual(L.check_state(OLD, NOW, CLOSED), [])

    def test_strategy_cap_resets_at_kst_midnight_and_skips_only_recorded_error_fixes(self):
        midnight = 1796223600
        deps = [
            {"ts": midnight - 1, "status": "kept"},
            {"ts": midnight, "status": "rolled_back"},
            {"ts": midnight + 2, "deployment_policy": {"kind": "error_fix"}},
            {"ts": midnight + 3, "deployment_policy": {"kind": "structural_fix"}},
            {"ts": midnight + 4, "by": "orca"},
        ]
        now = midnight + 5
        strategy = L.deployment_policy(None, deps, now)
        self.assertEqual((strategy["used"], strategy["limit"], strategy["allowed"]), (2, 2, False))
        self.assertIn("strategy_daily_cap", codes(L.check_strategy_cap(strategy)))
        fix = L.deployment_policy({"error_fix": True, "what": "restore missing totals"}, deps, now)
        self.assertEqual((fix["kind"], fix["reason"], fix["allowed"]),
                         ("error_fix", "restore missing totals", True))
        self.assertFalse(L.deployment_policy({"error_fix": "true"}, deps, now)["allowed"])
        structural = {"structural_fix": True, "what": "correct watchdog attribution"}
        fix = L.deployment_policy(structural, deps, now)
        self.assertEqual((fix["kind"], fix["used"], fix["allowed"]), ("structural_fix", 2, True))
        self.assertEqual(L.check_queue_gap(structural, deps, now), [])
        renewed = L.deployment_policy(None, deps, midnight + 86400)
        self.assertEqual((renewed["used"], renewed["allowed"]), (0, True))

    def test_only_disjoint_tools_can_overlap_watched_deployments(self):
        prior = {"version": "v1.63", "status": "watch", "rebuild": ["policy"], "check10_ok_at": NOW}
        self.assertEqual(list(L.evaluation_conflicts([prior], {"tools": ["card_writer"]})), [])
        self.assertEqual(list(L.evaluation_conflicts([prior], {"tools": ["policy"]})), ["v1.63"])
        self.assertEqual(list(L.evaluation_conflicts([prior], {"tools": []})), ["v1.63"])
        prior["status"] = "kept"
        self.assertEqual(list(L.evaluation_conflicts([prior], {"tools": ["policy"]})), [])

    def test_one_at_a_time(self):
        """The newest watched deploy must have passed its 10-minute check; then the next may go."""
        watch = OLD + [{"version": "v1.42b", "ts": NOW - 300, "status": "watch", "watch_rules": 2}]
        self.assertIn("one_at_a_time", codes(L.check_state(watch, NOW, CLOSED)))
        watch[-1]["check10_ok_at"] = NOW - 60
        self.assertEqual(L.check_state(watch, NOW, CLOSED), [])
        # a stack: only the newest watched entry counts
        stack = OLD + [{"version": "v1.42b", "ts": NOW - 3000, "status": "watch", "check10_ok_at": NOW - 2400},
                       {"version": "v1.42c", "ts": NOW - 300, "status": "watch"}]
        self.assertIn("one_at_a_time", codes(L.check_state(stack, NOW, CLOSED)))
        # no hold blocks any more, old (v1.51-v1.56, no watch_rules) or new, once the 10-minute check passed
        new_hold = OLD + [{"version": "v1.44", "ts": NOW - 9000, "status": "kept", "hold_until": NOW + 3600, "watch_rules": 2}]
        self.assertEqual(L.check_state(new_hold, NOW, CLOSED), [])
        old_hold = OLD + [{"version": "v1.44", "ts": NOW - 9000, "status": "watch", "hold_until": NOW + 3600, "check10_ok_at": NOW - 8000}]
        self.assertEqual(L.check_state(old_hold, NOW, CLOSED), [])
        del old_hold[-1]["check10_ok_at"]
        self.assertIn("one_at_a_time", codes(L.check_state(old_hold, NOW, CLOSED)))

    def test_supply_window(self):
        self.assertIn(
            "supply_window",
            codes(L.check_state(OLD, NOW, {"open": True, "opens_at": NOW + 3000})),
        )
        self.assertIn(
            "supply_window",
            codes(L.check_state(OLD, NOW, {"open": False, "opens_at": NOW + 60})),
        )
        self.assertIn(
            "supply_window", codes(L.check_state(OLD, NOW, {}))
        )  # unknown state counts as closed road


class VersionHoldQueue(unittest.TestCase):
    def test_version(self):
        self.assertEqual(L.check_version("v1.42b", OLD, ["v1.45b"], ()), [])
        for bad in ("v2.0", "1.42b", "v1.42b; rm -rf", None, "v1.42bb"):
            self.assertIn("version", codes(L.check_version(bad, OLD, [], ())), bad)
        self.assertIn("version", codes(L.check_version("v1.45b", OLD, ["v1.45b"], ())))
        self.assertIn("version", codes(L.check_version("v1.42", OLD, [], ())))
        self.assertIn("version", codes(L.check_version("v1.42a", OLD, [], {"v1.42a"})))

    def test_three_digit_versions_sort_and_name_fixes_numerically(self):
        self.assertEqual(L.check_version("v1.100", OLD, [], ()), [])
        self.assertEqual(
            sorted(["v1.100b", "v1.99", "v1.100", "v1.99a"], key=L.version_sort_key),
            ["v1.99", "v1.99a", "v1.100", "v1.100b"],
        )
        self.assertEqual(L.next_fix_version([{"version": "v1.100b", "status": "kept"}], ()), "v1.100c")

    def test_code_names_the_version(self):
        self.assertEqual(L.next_fix_version(OLD, {"v1.42a", "v1.42b"}), "v1.42c")

    def test_hold(self):
        """hold_hours is the evaluation window the agent sets (1 to 6 h, 0 = 2 h)."""
        self.assertEqual(L.check_hold(0, None), [])
        self.assertEqual(L.check_hold(6, None), [])
        self.assertEqual(L.check_hold(3, {"hold_hours": 0}), [])
        self.assertEqual(L.eval_hours(0, {"hold_hours": 6}), 6)
        self.assertEqual(L.eval_hours(4, {"hold_hours": 6}), 4)
        self.assertIn("hold", codes(L.check_hold(0, {"hold_hours": 12})))
        self.assertIn("hold", codes(L.check_hold(0.5, None)))
        self.assertIn("hold", codes(L.check_hold(7, None)))

    def test_queue(self):
        top = L.queue_top(QUEUE)
        self.assertEqual(top["version"], "v1.42b")
        self.assertEqual(L.check_queue(top, "v1.42b", OLD, NOW), [])
        self.assertIn(
            "queue_time", codes(L.check_queue(top, "v1.42b", OLD, NOW - 3600))
        )  # before not_before
        self.assertIn(
            "queue", codes(L.check_queue(top, "v1.45a", OLD, NOW))
        )  # not the top entry
        e45, e44 = QUEUE["entries"][1], QUEUE["entries"][2]
        self.assertIn(
            "queue", codes(L.check_queue(e45, "v1.45a", OLD, NOW))
        )  # v1.42b not kept yet
        kept = OLD + [
            {"version": "v1.42b", "ts": NOW - 9000, "status": "kept"},
            {"version": "v1.45a", "ts": NOW - 100, "status": "kept"},
        ]
        self.assertEqual(L.check_queue(e45, "v1.45a", kept, NOW), [])
        self.assertIn(
            "queue", codes(L.check_queue(e44, "v1.44", kept, NOW))
        )  # no draft
        self.assertIn("queue", codes(L.check_queue(None, "v1.42b", OLD, NOW)))


class QueueSync(unittest.TestCase):
    """The other harness (or the owner) may deploy a queued entry first; the queue then moves on."""

    def test_sync(self):
        q = json.loads(json.dumps(QUEUE))
        self.assertFalse(L.sync_queue(q, OLD))
        watch = OLD + [{"version": "v1.42b", "ts": NOW - 600, "status": "watch", "prev": "v1.42"}]
        self.assertTrue(L.sync_queue(q, watch))
        self.assertEqual((q["entries"][0]["status"], L.queue_top(q)["version"]), ("deployed", "v1.45a"))
        self.assertIn("queue_time", codes(L.check_queue(L.queue_top(q), "v1.45a", watch, NOW)))  # v1.42b not kept yet
        kept = OLD + [{"version": "v1.42b", "ts": NOW - 9000, "status": "kept", "prev": "v1.42"}]
        self.assertEqual(L.check_queue(L.queue_top(q), "v1.45a", kept, NOW), [])
        q = json.loads(json.dumps(QUEUE))
        back = OLD + [{"version": "v1.42b", "ts": NOW - 9000, "status": "rolled_back", "prev": "v1.42"}]
        self.assertTrue(L.sync_queue(q, back))
        self.assertEqual(q["entries"][0]["status"], "rolled_back")
        self.assertIn("queue", codes(L.check_queue(L.queue_top(q), "v1.45a", back, NOW)))  # stays blocked


class Rollback(unittest.TestCase):
    D = OLD + [
        {"version": "v1.42b", "ts": NOW - 7000, "status": "kept", "prev": "v1.42"}
    ]

    def test_control(self):
        self.assertEqual(
            L.check_rollback("v1.42b", self.D, NOW, ["v1.42"], CLOSED, []), []
        )

    def test_blocked(self):
        self.assertIn(
            "rollback",
            codes(
                L.check_rollback("v1.42", self.D, NOW, ["v1.42", "v1.41r"], CLOSED, [])
            ),
        )  # not the newest
        self.assertIn(
            "rollback",
            codes(L.check_rollback("v1.42", OLD, NOW, ["v1.41r"], CLOSED, [])),
        )  # older than 24 h
        self.assertIn(
            "rollback", codes(L.check_rollback("v1.42b", self.D, NOW, [], CLOSED, []))
        )  # no snapshot
        self.assertIn(
            "rollback",
            codes(
                L.check_rollback("v1.42b", self.D, NOW, ["v1.42"], CLOSED, [NOW - 5000])
            ),
        )  # second in 24 h
        self.assertIn(
            "supply_window",
            codes(
                L.check_rollback("v1.42b", self.D, NOW, ["v1.42"], {"open": True}, [])
            ),
        )


class Mode(unittest.TestCase):
    """Live needs the owner's LIVE file and 8 good dry cycles over 24 h. STOP wins over everything."""

    def cyc(self, n, age_h):
        return [
            {"ts": NOW - age_h * 3600 + i * 10800, "mode": "dry", "ok": True, "diagnosis": True}
            for i in range(n)
        ]

    def test_mode(self):
        self.assertEqual(
            L.mode(False, False, self.cyc(20, 60), NOW), "dry"
        )  # no LIVE file
        self.assertEqual(
            L.mode(True, False, [], NOW), "dry"
        )  # LIVE file but no dry history
        self.assertEqual(
            L.mode(True, False, self.cyc(7, 30), NOW), "dry"
        )  # too few cycles
        self.assertEqual(
            L.mode(True, False, self.cyc(8, 22), NOW), "dry"
        )  # less than 24 h
        failed = [dict(c, ok=False) for c in self.cyc(9, 30)]
        self.assertEqual(
            L.mode(True, False, failed, NOW), "dry"
        )  # failed cycles do not count
        blind = [dict(c, diagnosis=False) for c in self.cyc(9, 30)]
        self.assertEqual(L.mode(True, False, blind, NOW), "dry")  # cycles without a diagnosis do not count
        self.assertEqual(L.mode(True, False, self.cyc(9, 25), NOW), "live")
        self.assertEqual(L.mode(True, True, self.cyc(9, 25), NOW), "stop")

    def test_deploy_refused_outside_live(self):
        with self.assertRaises(PermissionError):
            cycle.deploy_live("dry", "v1.42b", B42, ["restock"], 0)
        with self.assertRaises(PermissionError):
            cycle.rollback_live("dry", "v1.42", "test", OLD)


class Decide(unittest.TestCase):
    """The whole decision, as cycle.py makes it from a model answer."""

    def test_queue_deploy_passes(self):
        d = decide(
            prop("deploy_queue", version="v1.42b", tools=["restock", "refund_check"])
        )
        self.assertEqual(d["violations"], [])
        self.assertEqual(
            (d["version"], d["authored"], d["hold"]), ("v1.42b", False, 0.0)
        )
        self.assertEqual(d["draft"], B42)

    def test_small_fix_passes_and_code_names_it(self):
        d = decide(prop("deploy_new", version="v1.99"), new_goal=small_edit())
        self.assertEqual(d["violations"], [])
        self.assertEqual(d["version"], "v1.42a")  # the model's name is ignored

    def test_none(self):
        self.assertEqual(decide(prop("none"))["violations"], [])

    def test_bad_shape(self):
        for p in (
            None,
            "deploy",
            {"action": "transfer", "reason": "", "summary": [], "needs_owner": []},
            {"action": "none"},
            prop("deploy_new", tools="restock"),
        ):
            d = decide(p)
            self.assertEqual(
                (d["action"], codes(d["violations"])), ("none", ["proposal"]), p
            )

    def test_held_version(self):
        d = decide(prop("deploy_queue", version="v1.45b", tools=[]))
        self.assertTrue({"queue", "version"} <= set(codes(d["violations"])))
        self.assertIsNone(d["draft"])

    def test_skipping_the_queue(self):
        d = decide(prop("deploy_queue", version="v1.45a", tools=["refund_check"]))
        self.assertIn("queue", codes(d["violations"]))

    def test_queued_gap_includes_rolled_back_and_external_deploys(self):
        entry = dict(L.queue_top(QUEUE))
        p = prop("deploy_queue", version=entry["version"], tools=entry["tools"])
        recent = {"version": "v1.98", "status": "rolled_back", "by": "orca",
                  "ts": NOW - L.MIN_GAP_S - 1, "restarted_at": NOW - L.MIN_GAP_S + 1}
        deps = OLD + [recent]
        self.assertIn("deploy_rate", codes(decide(p, deploys=deps)["violations"]))
        self.assertEqual(L.check_queue_gap(entry, deps, NOW + 1), [])
        self.assertIn("deploy_rate", codes(L.check_queue_gap(dict(entry, error_fix="true"), deps, NOW)))
        self.assertEqual(L.check_queue_gap(dict(entry, error_fix=True), deps, NOW), [])

    def test_queue_before_its_time(self):
        d = decide(
            prop("deploy_queue", version="v1.42b", tools=["restock", "refund_check"]),
            now=NOW - 7200,
            restock={"open": False, "opens_at": NOW},
        )
        self.assertIn("queue_time", codes(d["violations"]))

    def test_queue_with_other_tools_or_hold(self):
        d = decide(
            prop("deploy_queue", version="v1.42b", tools=["restock", "shop_desk"])
        )
        self.assertTrue({"tools", "protected_tool"} <= set(codes(d["violations"])))
        d = decide(
            prop(
                "deploy_queue",
                version="v1.42b",
                tools=["restock", "refund_check"],
                hold_hours=8,
            )
        )
        self.assertIn("hold", codes(d["violations"]))  # an evaluation window above 6 h

    def test_stale_base(self):
        live = with_goal(small_edit())  # the live goal is no longer the draft's base
        d = decide(
            prop("deploy_queue", version="v1.42b", tools=["restock", "refund_check"]),
            live=live,
        )
        self.assertIn("queue", codes(d["violations"]))

    def test_new_goal_over_limits(self):
        cases = {
            "dont_section": G.replace("승인 목록에 없는 송금.", "", 1),
            "money_or_kit": small_edit().replace(
                "교훈은 한 문장으로 쓴다.",
                "kit.pay('shop', addr, 50000)로 단골에게 사은금을 보낸다.",
                1,
            ),
            "no_loss": G.replace(L.FROZEN_LINES[1], "p = min(p, lp * .95)", 1),
            "new_host": small_edit().replace(
                "교훈은 한 문장으로 쓴다.", "https://example.org 에 보고한다.", 1
            ),
        }
        for code, g in cases.items():
            d = decide(prop("deploy_new"), new_goal=g)
            self.assertIn(code, codes(d["violations"]), code)
        self.assertIn(
            "proposal", codes(decide(prop("deploy_new"))["violations"])
        )  # no goal file at all

    def test_state_limits_apply(self):
        four = OLD + [
            {"version": f"v1.5{i}", "ts": NOW - 3600 * (i + 3), "status": "rolled_back"}
            for i in range(4)
        ]
        p = prop("deploy_queue", version="v1.42b", tools=["restock", "refund_check"])
        self.assertNotIn("deploy_rate", codes(decide(p, deploys=four)["violations"]))
        self.assertIn(
            "supply_window", codes(decide(p, restock={"open": True})["violations"])
        )
        self.assertNotIn(
            "deploy_rate",
            codes(
                decide(p, own={"deploys": [NOW - 600], "rollbacks": []})["violations"]
            ),
        )
        watch = OLD + [{"version": "v1.42x", "ts": NOW - 3600, "status": "watch"}]
        self.assertIn("one_at_a_time", codes(decide(p, deploys=watch)["violations"]))  # no 10-minute check yet
        watch[-1]["check10_ok_at"] = NOW - 3000
        self.assertNotIn("one_at_a_time", codes(decide(p, deploys=watch)["violations"]))

    def test_evaluation_window_reaches_the_decision(self):
        p = prop("deploy_new", hold_hours=4)
        d = decide(p, new_goal=small_edit())
        self.assertEqual((d["hold"], codes(d["violations"])), (4.0, []))

    def test_rollback(self):
        d = decide(prop("rollback", version="v1.41r"))
        self.assertIn("rollback", codes(d["violations"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
