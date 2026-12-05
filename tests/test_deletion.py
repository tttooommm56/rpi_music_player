import unittest

try:
    import pygame
except ImportError:
    raise unittest.SkipTest("pygame requis")

from player.deletion import DELETING_NAME, delete_playlist, finish_pending_deletions
from player.input import LONG_PRESS, TAP, TOUCH_DOWN, TOUCH_UP, Event
from player.ui.screens import ConfirmDeleteScreen, PlaylistsScreen, TracksScreen

from tests.test_ui import Clock, UiTestCase


class DeletionTests(UiTestCase):
    def setUp(self):
        super().setUp()
        processed = self.inbox / "processed"
        processed.mkdir(parents=True)
        self.csv = processed / "RMPlaylist_toto_20260101000000.csv"
        self.other_csv = processed / "RMPlaylist_bribri_20260101000000.csv"
        self.m3u = processed / "toto.m3u"
        self.other_m3u = processed / "bribri.m3u"
        self.pending_csv = self.inbox / "RMPlaylist_toto_20260202000000.csv"
        for f in (self.csv, self.other_csv, self.m3u, self.other_m3u, self.pending_csv):
            f.write_text("x")

    def test_delete_playlist_removes_folder_and_archived_csv_only(self):
        delete_playlist(self.music, self.inbox, "toto")
        self.assertFalse((self.music / "toto").exists())
        self.assertTrue((self.music / "bribri").exists())
        self.assertFalse(self.csv.exists())
        self.assertFalse(self.m3u.exists())
        self.assertTrue(self.other_csv.exists())
        self.assertTrue(self.other_m3u.exists())
        self.assertTrue(self.pending_csv.exists())

    def test_finish_pending_deletions_resumes_marked_folders(self):
        (self.music / "toto" / DELETING_NAME).touch()
        self.assertEqual(finish_pending_deletions(self.music, self.inbox), ["toto"])
        self.assertFalse((self.music / "toto").exists())
        self.assertTrue((self.music / "bribri").exists())
        self.assertFalse(self.csv.exists())

    def open_confirm(self):
        self.tap(100, self.row_y(1))
        self.app.on_gesture(Event(LONG_PRESS, 100, 10))
        self.assertEqual(self.stack_types()[-1], ConfirmDeleteScreen)
        return self.app.screens.current

    def test_simple_tap_never_opens_confirmation(self):
        self.tap(100, self.row_y(1))
        self.tap(100, 10)
        self.assertEqual(self.stack_types(), [PlaylistsScreen, TracksScreen])

    def test_long_press_on_back_button_does_nothing(self):
        self.tap(100, self.row_y(1))
        self.app.on_gesture(Event(LONG_PRESS, 20, 10))
        self.assertEqual(self.stack_types(), [PlaylistsScreen, TracksScreen])

    def test_no_returns_to_tracks_without_deleting(self):
        screen = self.open_confirm()
        self.tap(*screen.no.rect.center)
        self.assertEqual(self.stack_types(), [PlaylistsScreen, TracksScreen])
        self.assertTrue((self.music / "toto").exists())

    def test_yes_tap_or_early_release_does_not_delete(self):
        screen = self.open_confirm()
        clock = Clock()
        screen.yes._clock = clock
        self.tap(*screen.yes.rect.center)
        x, y = screen.yes.rect.center
        self.app.handle(Event(TOUCH_DOWN, x, y))
        clock.t += 1.9
        self.app.update()
        self.assertGreater(screen.yes.progress, 0.9)
        self.app.handle(Event(TOUCH_UP, x, y))
        clock.t += 1.0
        self.app.update()
        self.assertEqual(screen.yes.progress, 0.0)
        self.assertTrue((self.music / "toto").exists())
        self.assertEqual(self.stack_types()[-1], ConfirmDeleteScreen)

    def test_holding_yes_deletes_and_returns_home(self):
        self.tap(100, self.row_y(1))
        self.tap(100, self.row_y(0))  # lecture de toto
        self.back()
        self.assertEqual(self.app.current_track.title, "Beat It")
        self.app.on_gesture(Event(LONG_PRESS, 100, 10))
        screen = self.app.screens.current
        clock = Clock()
        screen.yes._clock = clock
        x, y = screen.yes.rect.center
        self.app.handle(Event(TOUCH_DOWN, x, y))
        clock.t += 2.0
        self.app.update()
        self.assertEqual(self.stack_types(), [PlaylistsScreen])
        self.assertFalse((self.music / "toto").exists())
        self.assertFalse(self.csv.exists())
        self.assertEqual([p.name for p in self.app.library.playlists], ["bribri"])
        self.assertEqual(self.app.conversion.notification, "toto supprimée")
        self.assertIsNone(self.app.current_track)
        self.app.render(self.surface)

    def test_failure_is_reported_and_keeps_screens_consistent(self):
        screen = self.open_confirm()
        from unittest import mock

        with mock.patch("player.main.delete_playlist", side_effect=PermissionError), \
                self.assertLogs("player.main", level="ERROR"):
            self.assertFalse(self.app.delete_playlist(screen.playlist_name))
        self.assertEqual(self.app.conversion.notification, "Impossible de supprimer")
        self.assertEqual(self.stack_types(), [PlaylistsScreen, TracksScreen])


if __name__ == "__main__":
    unittest.main()
