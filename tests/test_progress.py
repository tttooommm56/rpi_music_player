import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from player.progress import ConversionMonitor, banner_for, notification_text


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class BannerTests(unittest.TestCase):
    def test_converting(self):
        banner = banner_for({"state": "converting", "playlist": "toto", "done": 2, "total": 5})
        self.assertEqual(banner.text, "⟳ toto : 2 / 5")
        self.assertAlmostEqual(banner.ratio, 0.4)

    def test_converting_without_total(self):
        banner = banner_for({"state": "converting", "playlist": "toto", "done": 3, "total": 0})
        self.assertEqual((banner.text, banner.ratio), ("⟳ toto : 0 / 0", 0.0))

    def test_waiting_network(self):
        banner = banner_for({"state": "waiting_network", "playlist": "toto"})
        self.assertEqual(banner.text, "Pas d'Internet, j'attends…")
        self.assertIsNone(banner.ratio)

    def test_error_lasts_one_minute(self):
        status = {"state": "error", "playlist": "toto"}
        self.assertEqual(banner_for(status, 59).text, "Playlist illisible, réessaie l'envoi")
        self.assertIsNone(banner_for(status, 60))

    def test_idle_and_unknown_states_have_no_banner(self):
        self.assertIsNone(banner_for({"state": "idle"}))
        self.assertIsNone(banner_for({"state": "n'importe quoi"}))
        self.assertIsNone(banner_for({}))

    def test_notification_text(self):
        result = {"playlist": "toto", "added": 3, "failed": 0}
        self.assertEqual(notification_text(result), "toto est prête ! 3 nouvelles chansons")
        self.assertEqual(
            notification_text({**result, "added": 1, "failed": 1}),
            "toto est prête ! 1 nouvelle chanson. 1 chanson n'a pas pu être ajoutée",
        )
        self.assertIn("2 chansons n'ont pas pu être ajoutées", notification_text({**result, "failed": 2}))


class MonitorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "converter.json"
        self.writes = 0
        self.clock = Clock()
        self.now = datetime(2026, 11, 12, 14, 0, 0)
        self.monitor = ConversionMonitor(tmp.name, self.clock, lambda: self.now)

    def write(self, data):
        self.path.write_text(json.dumps(data) if not isinstance(data, str) else data)
        self.writes += 1
        os.utime(self.path, (self.writes, self.writes))  # mtime distinct à chaque écriture

    def advance(self, seconds):
        self.clock.t += seconds
        self.now += timedelta(seconds=seconds)
        return self.monitor.update()

    def result(self, finished, added=3, failed=0):
        return {"state": "idle", "last_result": {
            "playlist": "toto", "added": added, "removed": 0, "failed": failed, "finished": finished}}

    def test_missing_file_means_no_banner_and_no_crash(self):
        self.assertFalse(self.monitor.update())
        self.assertIsNone(self.monitor.banner)

    def test_reads_only_every_2s_and_only_when_mtime_changes(self):
        self.write({"state": "converting", "playlist": "toto", "done": 1, "total": 5})
        self.assertTrue(self.monitor.update())
        self.assertEqual(self.monitor.banner.text, "⟳ toto : 1 / 5")
        self.write({"state": "converting", "playlist": "toto", "done": 2, "total": 5})
        self.assertFalse(self.advance(1))
        self.assertEqual(self.monitor.banner.text, "⟳ toto : 1 / 5")
        self.assertTrue(self.advance(1.5))
        self.assertEqual(self.monitor.banner.text, "⟳ toto : 2 / 5")
        before = self.monitor.status
        self.assertFalse(self.advance(2))
        self.assertIs(self.monitor.status, before)

    def test_corrupted_file_is_ignored(self):
        self.write({"state": "converting", "playlist": "toto", "done": 1, "total": 5})
        self.monitor.update()
        self.write("{pas du json")
        self.advance(2)
        self.assertIsNone(self.monitor.banner)
        self.write("[1, 2]")
        self.advance(2)
        self.assertIsNone(self.monitor.banner)

    def test_file_removed_clears_banner(self):
        self.write({"state": "waiting_network", "playlist": "toto"})
        self.monitor.update()
        self.assertIsNotNone(self.monitor.banner)
        self.path.unlink()
        self.assertTrue(self.advance(2))
        self.assertIsNone(self.monitor.banner)

    def test_error_banner_expires(self):
        self.write({"state": "error", "playlist": "toto", "updated": self.now.isoformat()})
        self.monitor.update()
        self.assertIsNotNone(self.monitor.banner)
        self.assertTrue(self.advance(61))
        self.assertIsNone(self.monitor.banner)

    def test_finish_notification_shown_once_for_five_seconds(self):
        self.write({"state": "converting", "playlist": "toto", "done": 0, "total": 3})
        self.monitor.update()
        self.write(self.result("2026-11-12T14:02:00"))
        self.advance(2)
        self.assertEqual(self.monitor.notification, "toto est prête ! 3 nouvelles chansons")
        self.assertTrue(self.advance(5))
        self.assertIsNone(self.monitor.notification)
        # Même `finished` réécrit (autre champ modifié) : pas de nouvelle notification.
        self.write({**self.result("2026-11-12T14:02:00"), "updated": "x"})
        self.advance(2)
        self.assertIsNone(self.monitor.notification)
        self.write(self.result("2026-11-12T14:10:00", added=1))
        self.advance(2)
        self.assertEqual(self.monitor.notification, "toto est prête ! 1 nouvelle chanson")

    def test_result_present_at_startup_is_not_announced(self):
        self.write(self.result("2026-11-12T13:00:00"))
        self.monitor.update()
        self.assertIsNone(self.monitor.notification)
        self.write(self.result("2026-11-12T13:30:00"))
        self.advance(2)
        self.assertIsNotNone(self.monitor.notification)

    def test_result_appearing_after_missing_file_is_announced(self):
        self.monitor.update()
        self.write(self.result("2026-11-12T13:30:00"))
        self.advance(2)
        self.assertIsNotNone(self.monitor.notification)


if __name__ == "__main__":
    unittest.main()
