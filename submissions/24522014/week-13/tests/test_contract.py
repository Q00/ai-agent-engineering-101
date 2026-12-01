import copy
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import contract  # noqa: E402
from contract import ContractError, digest, seal, verify  # noqa: E402

KEY = contract.DEMO_KEY


def good_body():
    return {
        "schema": "meshkit.transaction-contract/v1",
        "contract_id": "wk13-테스트-001",
        "created_at": 1795570000.5,
        "negotiation_hash": "ab" * 32,
        "parties": {"buyer": "구매자", "seller": "골목상회"},
        "offer": {"item": "두부 한 모", "quantity": 2, "unit_price": 5000,
                  "currency": "KRW", "total": 10000},
    }


# 모든 잎 필드: 경로와, 타입은 맞지만 값이 다른 대체 값
CHANGES = {
    ("schema",): "meshkit.transaction-contract/v2",
    ("contract_id",): "wk13-테스트-002",
    ("created_at",): 1795570001.5,
    ("negotiation_hash",): "cd" * 32,
    ("parties", "buyer"): "다른 구매자",
    ("parties", "seller"): "다른 가게",
    ("offer", "item"): "두부 두 모",
    ("offer", "quantity"): 3,
    ("offer", "unit_price"): 4999,
    ("offer", "currency"): "USD",
    ("offer", "total"): 9999,
}


def leaves(node, path=()):
    for name, value in node.items():
        if isinstance(value, dict):
            yield from leaves(value, path + (name,))
        else:
            yield path + (name,)


def put(node, path, value):
    for name in path[:-1]:
        node = node[name]
    node[path[-1]] = value


def drop(node, path):
    for name in path[:-1]:
        node = node[name]
    del node[path[-1]]


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.wrapper = seal(good_body(), KEY)

    def refused(self, wrapper, reason, key=KEY):
        with self.assertRaises(ContractError) as caught:
            verify(wrapper, key)
        self.assertIn(reason, str(caught.exception))

    def refused_body(self, body, reason):
        """seal도 거부하고, 해시와 태그를 새로 맞춘 wrapper도 거부한다."""
        with self.assertRaises(ContractError) as caught:
            seal(body, KEY)
        self.assertIn(reason, str(caught.exception))
        h = digest(body)
        tags = {r: contract.party_tag(h, r, KEY) for r in contract.ROLES}
        self.refused({"body": body, "hash": h, "auth_tags": tags}, reason)

    def test_good_contract(self):
        self.assertEqual(verify(self.wrapper, KEY), good_body())
        self.assertEqual(set(self.wrapper), {"body", "hash", "auth_tags"})
        self.assertNotEqual(self.wrapper["auth_tags"]["buyer"],
                            self.wrapper["auth_tags"]["seller"])

    def test_every_leaf_is_covered(self):
        self.assertEqual(set(leaves(good_body())), set(CHANGES))

    def test_change_each_field(self):
        for path, value in CHANGES.items():
            with self.subTest(path=path):
                w = copy.deepcopy(self.wrapper)
                put(w["body"], path, value)
                with self.assertRaises(ContractError):
                    verify(w, KEY)

    def test_valid_change_is_caught_by_hash(self):
        for path in [("contract_id",), ("created_at",), ("negotiation_hash",),
                     ("parties", "buyer"), ("parties", "seller"),
                     ("offer", "item")]:
            with self.subTest(path=path):
                w = copy.deepcopy(self.wrapper)
                put(w["body"], path, CHANGES[path])
                self.refused(w, "contract hash mismatch")
        w = copy.deepcopy(self.wrapper)  # 총액은 같은 5 * 2000
        w["body"]["offer"].update(quantity=5, unit_price=2000)
        self.refused(w, "contract hash mismatch")

    def test_rehashed_body_is_caught_by_tags(self):
        w = copy.deepcopy(self.wrapper)
        w["body"]["offer"]["item"] = "다른 물건"
        w["hash"] = digest(w["body"])
        self.refused(w, "auth_tags.buyer: tag mismatch")

    def test_missing_each_field(self):
        for path in CHANGES:
            with self.subTest(path=path):
                body = good_body()
                drop(body, path)
                self.refused_body(body, "unsupported contract schema"
                                  if path == ("schema",) else "missing key")

    def test_hash(self):
        w = copy.deepcopy(self.wrapper)
        w["hash"] = "0" * 64
        self.refused(w, "contract hash mismatch")
        for bad in (None, 1, "", self.wrapper["hash"].upper() + "z", "é" * 64):
            with self.subTest(bad=bad):
                w["hash"] = bad
                self.refused(w, "hash: not 64")

    def test_tags(self):
        for role in contract.ROLES:
            w = copy.deepcopy(self.wrapper)
            w["auth_tags"][role] = "0" * 64
            self.refused(w, f"auth_tags.{role}: tag mismatch")
            w["auth_tags"][role] = None
            self.refused(w, f"auth_tags.{role}: not 64")
            del w["auth_tags"][role]
            self.refused(w, "auth_tags: missing key")
        w = copy.deepcopy(self.wrapper)
        t = w["auth_tags"]
        t["buyer"], t["seller"] = t["seller"], t["buyer"]
        self.refused(w, "tag mismatch")
        w = copy.deepcopy(self.wrapper)
        w["auth_tags"]["platform"] = "0" * 64
        self.refused(w, "auth_tags: unknown key")
        w["auth_tags"] = None
        self.refused(w, "auth_tags: not an object")

    def test_wrong_key(self):
        self.refused(self.wrapper, "tag mismatch", key=b"another-key")

    def test_numbers(self):
        for name in ("quantity", "unit_price", "total"):
            for bad, reason in ((True, "not an integer"),
                                (10000.0, "not an integer"),
                                ("10000", "not an integer"),
                                (None, "not an integer"),
                                (0, "not positive"), (-1, "not positive"),
                                (2**53, "too large"), (10**400, "too large")):
                with self.subTest(name=name, bad=bad):
                    body = good_body()
                    body["offer"][name] = bad
                    self.refused_body(body, f"body.offer.{name}: {reason}")

    def test_bool_that_equals_one(self):
        body = good_body()
        body["offer"].update(quantity=True, unit_price=10000)
        self.refused_body(body, "body.offer.quantity: not an integer")

    def test_created_at(self):
        for bad in (True, "1", None, float("nan"), float("inf"), 0, -1,
                    2**53, 10**400):
            with self.subTest(bad=bad):
                body = good_body()
                body["created_at"] = bad
                self.refused_body(body, "body.created_at")

    def test_total_mismatch(self):
        body = good_body()
        body["offer"]["total"] = 10001
        self.refused_body(body, "not quantity * unit_price")

    def test_text_fields(self):
        for path in [("contract_id",), ("parties", "buyer"),
                     ("parties", "seller"), ("offer", "item")]:
            for bad in ("", "  ", None, 7):
                with self.subTest(path=path, bad=bad):
                    body = good_body()
                    put(body, path, bad)
                    self.refused_body(body, "not a non-empty string")
        body = good_body()
        body["offer"]["item"] = chr(0xD800)  # 짝 없는 surrogate
        with self.assertRaises(ContractError):
            seal(body, KEY)

    def test_same_parties_currency_negotiation_hash(self):
        body = good_body()
        body["parties"]["seller"] = body["parties"]["buyer"]
        self.refused_body(body, "the same")
        body = good_body()
        body["offer"]["currency"] = "USD"
        self.refused_body(body, "unsupported currency")
        for bad in ("ab", "AB" * 32, "zz" * 32, None):
            body = good_body()
            body["negotiation_hash"] = bad
            self.refused_body(body, "body.negotiation_hash")

    def test_unknown_keys(self):
        for path in [("x",), ("parties", "x"), ("offer", "x")]:
            body = good_body()
            put(body, path, 1)
            self.refused_body(body, "unknown key 'x'")
        w = dict(self.wrapper, x=1)
        self.refused(w, "wrapper: unknown key 'x'")
        for bad in (1, None, 10**5000):
            w = dict(self.wrapper)
            w[bad] = 1
            self.refused(w, "wrapper: key is not a string")

    def test_wrong_shapes(self):
        for bad in (None, [], "x", 1):
            self.refused(bad, "wrapper: not an object")
            self.refused(dict(self.wrapper, body=bad), "body: not an object")
            for name in ("parties", "offer"):
                body = good_body()
                body[name] = bad
                self.refused_body(body, f"body.{name}: not an object")

    def test_inputs_unchanged(self):
        body = good_body()
        wrapper = seal(body, KEY)
        self.assertEqual(body, good_body())
        wrapper["body"]["offer"]["item"] = "바꿈"
        self.assertEqual(body, good_body())
        before = copy.deepcopy(self.wrapper)
        returned = verify(self.wrapper, KEY)
        self.assertEqual(self.wrapper, before)
        returned["offer"]["item"] = "바꿈"
        self.assertEqual(self.wrapper, before)

    def test_key_order(self):
        def flip(node):
            if not isinstance(node, dict):
                return node
            return {k: flip(node[k]) for k in reversed(list(node))}
        flipped = flip(good_body())
        self.assertNotEqual(list(flipped), list(good_body()))
        self.assertEqual(seal(flipped, KEY), self.wrapper)

    def test_korean_round_trip(self):
        for ascii_only in (True, False):
            text = json.dumps(self.wrapper, ensure_ascii=ascii_only)
            back = json.loads(text)
            self.assertEqual(digest(back["body"]), self.wrapper["hash"])
            verify(back, KEY)
        self.assertIn("두부".encode("utf-8"),
                      contract.canonical(good_body()))

    def test_load_key(self):
        for value, expected in (("abc", b"abc"), ("", KEY)):
            with mock.patch.dict(os.environ, {contract.KEY_ENV: value}):
                self.assertEqual(contract.load_key(), expected)
        with mock.patch.dict(os.environ):
            os.environ.pop(contract.KEY_ENV, None)
            self.assertEqual(contract.load_key(), KEY)


if __name__ == "__main__":
    unittest.main()
