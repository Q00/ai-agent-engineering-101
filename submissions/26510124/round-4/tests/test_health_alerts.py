"""Owner-facing warnings: a nearly full disk and a refresh that has failed for a long time."""
from collections import namedtuple
import json
from pathlib import Path
import tempfile
import unittest

from operations_view import health_alerts, DISK_LOW

Usage = namedtuple('Usage', 'total used free')
ROOMY = Usage(2000*1024**3, 1000*1024**3, 1000*1024**3)


class HealthAlerts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        (self.root/'.local').mkdir()
    def tearDown(self): self.tmp.cleanup()

    def state(self, **row):
        (self.root/'.local/observation-refresh.json').write_text(json.dumps(row))

    def test_quiet_when_disk_has_room_and_refresh_works(self):
        self.state(at=1000, status='refreshed', last_success=1000)
        self.assertEqual(health_alerts(self.root, 1010, ROOMY), [])
        self.assertEqual(health_alerts(self.root/'missing', 1010, ROOMY), [])

    def test_low_disk_warns_with_free_space(self):
        alerts = health_alerts(self.root, 1010, Usage(2000*1024**3, 1995*1024**3, DISK_LOW-1))
        self.assertEqual(len(alerts), 1)
        self.assertIn('조치 필요', alerts[0]); self.assertIn('디스크', alerts[0]); self.assertIn('20.0GB', alerts[0])

    def test_short_failure_is_not_a_stall_but_a_long_one_names_the_reason(self):
        self.state(at=1100, status='failed', last_success=1000, detail='not_newer')
        self.assertEqual(health_alerts(self.root, 1110, ROOMY), [])
        self.state(at=5000, status='failed', last_success=1000, detail='observation_errors: x',
                   reconciliation_stop={'line': 160, 'check': 'row = json.loads(line)', 'error': 'JSONDecodeError: bad line'})
        alerts = health_alerts(self.root, 5010, ROOMY)
        self.assertEqual(len(alerts), 1)
        self.assertIn('66분째', alerts[0]); self.assertIn('JSONDecodeError', alerts[0])

    def test_stale_failure_record_of_a_stopped_service_is_not_repeated(self):
        self.state(at=1000, status='failed', last_success=100, detail='x')
        self.assertEqual(health_alerts(self.root, 9000, ROOMY), [])


if __name__ == '__main__': unittest.main()
