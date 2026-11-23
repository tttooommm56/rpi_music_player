import json
import tempfile
import unittest
from pathlib import Path

from player.audio import PAUSED, PLAYING, STOPPED, AudioPlayer
from player.library import Track


class FakeBackend:
    """Remplace pygame.mixer.music : `broken` liste les fichiers illisibles."""

    def __init__(self, broken=()):
        self.broken = set(broken)
        self.loaded = None
        self.busy = False
        self.pos_ms = 0
        self.volume = None

    def load(self, path):
        if path in self.broken:
            raise RuntimeError("illisible")
        self.loaded = path

    def play(self):
        self.busy = True
        self.pos_ms = 0

    def pause(self):
        self.busy = False

    def unpause(self):
        self.busy = True

    def stop(self):
        self.busy = False
        self.loaded = None

    def set_volume(self, volume):
        self.volume = volume

    def get_pos_ms(self):
        return self.pos_ms

    def get_busy(self):
        return self.busy

    def close(self):
        self.stop()


def make_tracks(*names):
    return [Track(n, "", 100.0, Path(f"/music/{n}.mp3")) for n in names]


class AudioPlayerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state_dir = Path(tmp.name)
        self.backend = FakeBackend()
        self.changes = 0
        self.player = self.make()

    def make(self, **kwargs):
        player = AudioPlayer(self.state_dir, backend=self.backend, **kwargs)
        player.on_change = self.count
        return player

    def count(self):
        self.changes += 1

    def titles(self):
        return [t.title for t in self.player.queue]

    def test_load_queue_starts_requested_track(self):
        tracks = make_tracks("a", "b", "c")
        self.player.load_queue(tracks, 1)
        self.assertEqual(self.player.state, PLAYING)
        self.assertEqual(self.player.current_track.title, "b")
        self.assertEqual(self.backend.loaded, tracks[1].path)
        self.assertGreater(self.changes, 0)

    def test_play_pause_toggles_and_restarts_when_stopped(self):
        self.player.load_queue(make_tracks("a", "b"))
        self.backend.pos_ms = 5000
        self.player.play_pause()
        self.assertEqual(self.player.state, PAUSED)
        self.assertEqual(self.player.position_s, 5.0)
        self.player.play_pause()
        self.assertEqual(self.player.state, PLAYING)
        self.player.next()
        self.player.next()
        self.assertEqual(self.player.state, STOPPED)
        self.player.play_pause()
        self.assertEqual(self.player.state, PLAYING)
        self.assertEqual(self.player.current_track.title, "a")

    def test_next_and_end_of_queue(self):
        self.player.load_queue(make_tracks("a", "b"))
        self.player.next()
        self.assertEqual(self.player.current_track.title, "b")
        self.backend.busy = False
        self.player.update()
        self.assertEqual(self.player.state, STOPPED)
        self.assertEqual(self.player.index, 0)
        self.assertTrue(self.player.finished)
        self.player.play_pause()
        self.assertFalse(self.player.finished)

    def test_end_of_track_moves_to_next(self):
        self.player.load_queue(make_tracks("a", "b"))
        self.backend.busy = False
        self.player.update()
        self.assertEqual(self.player.current_track.title, "b")
        self.assertEqual(self.player.state, PLAYING)

    def test_paused_track_is_not_considered_finished(self):
        self.player.load_queue(make_tracks("a", "b"))
        self.player.play_pause()
        self.player.update()
        self.assertEqual(self.player.current_track.title, "a")
        self.assertEqual(self.player.state, PAUSED)

    def test_previous_restarts_after_3s_else_goes_back(self):
        self.player.load_queue(make_tracks("a", "b", "c"), 2)
        self.backend.pos_ms = 3500
        self.player.previous()
        self.assertEqual(self.player.current_track.title, "c")
        self.assertEqual(self.player.position_s, 0.0)
        self.backend.pos_ms = 2000
        self.player.previous()
        self.assertEqual(self.player.current_track.title, "b")
        self.player.previous()
        self.player.previous()
        self.assertEqual(self.player.current_track.title, "a")
        self.assertEqual(self.player.state, PLAYING)

    def test_unreadable_track_is_skipped(self):
        tracks = make_tracks("a", "b", "c")
        self.backend.broken = {tracks[1].path}
        self.player.load_queue(tracks, 1)
        self.assertEqual(self.player.current_track.title, "c")
        self.assertEqual(self.player.state, PLAYING)

    def test_all_unreadable_stops(self):
        tracks = make_tracks("a", "b")
        self.backend.broken = {t.path for t in tracks}
        self.player.load_queue(tracks)
        self.assertEqual(self.player.state, STOPPED)

    def test_volume_is_bounded_persisted_and_restored(self):
        self.player.volume_up()
        self.assertEqual(self.player.volume, 70)
        self.assertEqual(self.backend.volume, 0.7)
        for _ in range(20):
            self.player.volume_up()
        self.assertEqual(self.player.volume, 100)
        for _ in range(20):
            self.player.volume_down()
        self.assertEqual(self.player.volume, 0)
        self.player.volume_up()
        saved = json.loads((self.state_dir / "player.json").read_text())
        self.assertEqual(saved, {"volume": 10})
        self.assertEqual(self.make().volume, 10)

    def test_last_playlist_is_persisted_with_volume(self):
        self.player.remember_playlist("toto")
        self.player.volume_up()
        saved = json.loads((self.state_dir / "player.json").read_text())
        self.assertEqual(saved, {"volume": 70, "last_playlist": "toto"})
        self.assertEqual(self.make().last_playlist, "toto")

    def test_default_volume_when_no_or_invalid_state(self):
        self.assertEqual(self.player.volume, 60)
        (self.state_dir / "player.json").write_text("pas du json")
        self.assertEqual(self.make(default_volume=40).volume, 40)

    def test_sync_removes_current_track_and_plays_next(self):
        tracks = make_tracks("a", "b", "c")
        self.player.load_queue(tracks, 1)
        self.player.sync({tracks[0].path, tracks[2].path})
        self.assertEqual(self.titles(), ["a", "c"])
        self.assertEqual(self.player.current_track.title, "c")
        self.assertEqual(self.player.state, PLAYING)

    def test_sync_removing_last_current_track_stops(self):
        tracks = make_tracks("a", "b")
        self.player.load_queue(tracks, 1)
        self.player.sync({tracks[0].path})
        self.assertEqual(self.player.state, STOPPED)
        self.assertEqual(self.player.current_track.title, "a")

    def test_sync_removing_earlier_track_keeps_current(self):
        tracks = make_tracks("a", "b", "c")
        self.player.load_queue(tracks, 2)
        self.player.sync({tracks[1].path, tracks[2].path})
        self.assertEqual(self.player.current_track.title, "c")
        self.assertEqual(self.player.state, PLAYING)
        self.assertEqual(self.backend.loaded, tracks[2].path)


if __name__ == "__main__":
    unittest.main()
