import tempfile
import unittest
from pathlib import Path

from player.config import Config, from_dict, load_config


class ConfigTests(unittest.TestCase):
    def test_defaults_when_file_missing(self):
        cfg = load_config(Path(tempfile.gettempdir()) / "absent-config.toml")
        self.assertEqual(cfg, Config())
        self.assertEqual(cfg.display.width, 240)
        self.assertEqual(cfg.buttons.k2, 23)

    def test_partial_override(self):
        cfg = from_dict({"display": {"rotation": 90}, "audio": {"default_volume": 30}})
        self.assertEqual(cfg.display.rotation, 90)
        self.assertEqual(cfg.audio.default_volume, 30)
        self.assertEqual(cfg.display.framebuffer, "/dev/fb1")
        self.assertEqual(cfg.audio.volume_step, 10)

    def test_invalid_values_keep_default_and_warn(self):
        data = {
            "display": {"rotation": 45, "width": "large"},
            "buttons": {"long_press_s": -1, "active_low": "yes"},
            "touch": {"calibration": [1, 2, 3]},
            "log": {"level": "LOUD"},
            "audio": {"unknown": 1},
            "nothing": {},
        }
        with self.assertLogs("player.config", level="WARNING") as logs:
            cfg = from_dict(data)
        self.assertEqual(len(logs.records), 8)
        self.assertEqual(cfg, Config())

    def test_load_from_file_and_broken_toml(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good.toml"
            good.write_text('[log]\nlevel = "debug"\n[paths]\nmusic = "/tmp/m"\n')
            cfg = load_config(good)
            self.assertEqual(cfg.log.level, "DEBUG")
            self.assertEqual(cfg.paths.music, "/tmp/m")

            bad = Path(tmp) / "bad.toml"
            bad.write_text("[log\n")
            with self.assertLogs("player.config", level="WARNING"):
                self.assertEqual(load_config(bad), Config())

    def test_repository_config_matches_defaults(self):
        repo_config = Path(__file__).resolve().parent.parent / "config.toml"
        self.assertEqual(load_config(repo_config), Config())


if __name__ == "__main__":
    unittest.main()
