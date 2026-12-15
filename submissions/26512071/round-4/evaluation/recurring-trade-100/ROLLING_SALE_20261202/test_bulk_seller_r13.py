"""r13 bulk lots, seller side: one lot receipt (one tx, 3 units) -> 3 held offers, each floor = own goods + ceil(gas/3),
identical in staged rolling.held_offers, rolling_select.held_floor and sale_service.held_terms; malformed lot -> none."""
import json, sqlite3, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_rolling_start as TR                     # noqa: E402  (installs the staged modules first)
ss, rl, rs = TR.ss, TR.rl, TR.rs

SKU, UNITS, GOODS = 'Glot00001', ['u-lota', 'u-lotb', 'u-lotc'], [1000, 1100, 1200]
CREDITS = 3330                                       # lot total (goods + fees)
RESERVE_WEI = 1021410000000000000                    # reservation gas 1022 credits -> share ceil(1022/3) = 341


def root_with(facts):
    root = Path(tempfile.mkdtemp())
    db = root / rl.DB_REL
    db.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(db)
    c.executescript("""
        create table batch_units(id integer primary key, credits text, status text, signed_hash text);
        create table batch_decisions(id integer primary key, decision blob, raw_sha256 text, sku text);
        create table batch_tx_intents(unit_id integer primary key, value text, total_wei text, status text, signed_hash text);
        create table batch_outcomes(intent_id integer primary key, status text);
        create table batch_hold_receipts(id integer primary key, unit_id integer, decision_id integer, unit_index integer,
            sku text, quote_id text, tx_hash text, state text, ready integer, acquisition_mode text, facts blob,
            facts_sha256 text, cert blob, cert_sha256 text, approval blob, approval_sha256 text,
            catalog_snapshot_sha256 text, recorded real);""")
    c.execute("insert into batch_units values (7, ?, 'signed', '0xlot')", (str(CREDITS),))
    c.execute("insert into batch_decisions values (3, ?, ?, ?)", (json.dumps({'sku': SKU, 'resale_credits': 2500}), 'd' * 64, SKU))
    c.execute("insert into batch_tx_intents values (7, ?, ?, 'signed', '0xlot')",
              (str(CREDITS * 10**15), str(CREDITS * 10**15 + RESERVE_WEI)))
    c.execute("insert into batch_outcomes values (7, 'confirmed')")
    c.execute("insert into batch_hold_receipts values (11, 7, 3, 1, ?, 'q-lot', '0xlot', 'held_pending_registration', 0, "
              "'hold_pending_registration', ?, 'f', '{}', 'c', '{}', 'a', 's', 1)", (SKU, json.dumps(facts)))
    c.commit(); c.close()
    return root


INV = {'units': [{'unit': u, 'sku': SKU, 'grade': 'B', 'kind': 'goods', 'cost': g} for u, g in zip(UNITS, GOODS)]}
GOOD = {'qid': 'q-lot', 'unit': UNITS[0], 'sku': SKU, 'grade': 'B', 'cost': CREDITS, 'lot': {'n': 3, 'units': UNITS}}


class SellerLot(unittest.TestCase):
    def test_three_offers_split_gas_all_consumers_agree(self):
        root = root_with(GOOD)
        offers, skipped = rl.held_offers(root, INV, {SKU: 'lot item'}, 0, root, ss.HELD_KINDS['fixture'])
        self.assertEqual(skipped, {})
        self.assertEqual([(o['unit'], o['price_source']['floor_credits'], o['price_source']['gas_credits']) for o in offers],
                         [(u, g + 341, 341) for u, g in zip(UNITS, GOODS)])
        for o, u in zip(offers, INV['units']):
            self.assertEqual(rs.held_floor(root, u)[0], o['price_source']['floor_credits'])
            v = dict(o, not_after=10 ** 12)
            self.assertEqual(ss.held_terms(v, root, 'fixture', 0)['floor'], o['price_source']['floor_credits'])
        self.assertEqual(rs.held_units(root), set(UNITS))

    def test_foreign_unit_refused_by_held_terms(self):
        root = root_with(GOOD)
        offers, _ = rl.held_offers(root, INV, {SKU: 'x'}, 0, root, ss.HELD_KINDS['fixture'])
        v = dict(offers[1], unit='u-notinlot', not_after=10 ** 12)
        with self.assertRaises(ss.sn.Refuse):
            ss.held_terms(v, root, 'fixture', 0)

    def test_malformed_lot_prices_nothing(self):
        root = root_with(dict(GOOD, lot={'n': 2, 'units': UNITS}))
        offers, _ = rl.held_offers(root, INV, {SKU: 'x'}, 0, root, ss.HELD_KINDS['fixture'])
        self.assertEqual(offers, [])
        self.assertEqual(rs.held_units(root), set())
        with self.assertRaises(ValueError):
            rs.held_floor(root, INV['units'][0])

    def test_single_unit_receipt_unchanged(self):
        root = root_with({'qid': 'q', 'unit': UNITS[0], 'sku': SKU, 'grade': 'B', 'cost': CREDITS})
        offers, _ = rl.held_offers(root, INV, {SKU: 'x'}, 0, root, ss.HELD_KINDS['fixture'])
        self.assertEqual([(o['unit'], o['price_source']['floor_credits']) for o in offers], [(UNITS[0], 1000 + 1022)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
