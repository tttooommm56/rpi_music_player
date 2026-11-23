import dataclasses
import json
import tempfile
import unittest
from pathlib import Path

try:
    import pygame
except ImportError:
    raise unittest.SkipTest("pygame requis")

from player.config import Config
from player.input import BUTTON_LONG, BUTTON_SHORT, DRAG, TAP, Event
from player.main import App
from player.ui import theme
from player.ui.screens import ConfirmShutdownScreen, GoodbyeScreen, NowPlayingScreen, PlaylistsScreen, TracksScreen, format_time, wrap, wrap_ellipsis
from player.ui.widgets import HEADER_H, MINIPLAYER_H, ROW_H, Button, ListView, truncate

from tests.test_audio import FakeBackend
from tests.test_library import make_mp3


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class WidgetTests(unittest.TestCase):
    def test_truncate_adds_ellipsis_within_width(self):
        pygame.font.init()
        font = pygame.font.Font(None, 24)
        self.assertEqual(truncate("Court", font, 200), "Court")
        short = truncate("Un titre vraiment beaucoup trop long pour la ligne", font, 100)
        self.assertTrue(short.endswith("…"))
        self.assertLessEqual(font.size(short)[0], 100)

    def test_wrap(self):
        pygame.font.init()
        font = pygame.font.Font(None, 24)
        lines = wrap("un deux trois quatre cinq six sept huit", font, 80)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(font.size(line)[0] <= 80 for line in lines))

    def test_button_touch_area_is_at_least_48px(self):
        button = Button((10, 10, 20, 20))
        self.assertTrue(button.contains(10 - 10, 10 - 10))
        self.assertTrue(button.contains(10 + 20 + 9, 10 + 20 + 9))
        self.assertFalse(button.contains(10 + 20 + 20, 10))

    def test_button_highlight_lasts_150ms(self):
        clock = Clock()
        button = Button((0, 0, 60, 60), "x", clock=clock)
        button.press()
        self.assertTrue(button.highlighted())
        self.assertFalse(button.update())
        clock.t += 0.16
        self.assertFalse(button.highlighted())
        self.assertTrue(button.update())
        self.assertFalse(button.update())

    def make_list(self, count, clock=None):
        view = ListView((0, HEADER_H, 240, 4 * ROW_H), lambda *a: None, clock=clock or Clock())
        view.set_items(list(range(count)))
        return view

    def test_index_at_follows_scroll_offset(self):
        view = self.make_list(50)
        self.assertEqual(view.index_at(10, HEADER_H + 5), 0)
        self.assertEqual(view.index_at(10, HEADER_H + ROW_H), 1)
        view.on_drag(-(2 * ROW_H + 10))  # le doigt monte : le contenu défile vers le bas
        self.assertEqual(view.index_at(10, HEADER_H + 5), 2)
        self.assertEqual(view.index_at(10, HEADER_H + ROW_H - 15), 2)
        self.assertEqual(view.index_at(10, HEADER_H + ROW_H - 5), 3)
        self.assertIsNone(view.index_at(10, HEADER_H - 1))

    def test_index_at_outside_items(self):
        view = self.make_list(2)
        self.assertEqual(view.index_at(10, HEADER_H + ROW_H + 1), 1)
        self.assertIsNone(view.index_at(10, HEADER_H + 2 * ROW_H + 1))

    def test_scroll_is_clamped_and_kept_on_item_update(self):
        view = self.make_list(10)
        view.on_drag(1000)
        self.assertEqual(view.offset, 0)
        view.on_drag(-100000)
        self.assertEqual(view.offset, 6 * ROW_H)
        view.set_items(list(range(11)))
        self.assertEqual(view.offset, 6 * ROW_H)
        view.set_items(list(range(5)))
        self.assertEqual(view.offset, ROW_H)

    def test_inertia_continues_then_stops(self):
        clock = Clock()
        view = self.make_list(50, clock)
        for _ in range(3):
            clock.t += 0.016
            view.on_drag(-10)
        offset = view.offset
        clock.t += 0.1
        self.assertTrue(view.update())
        self.assertGreater(view.offset, offset)
        for _ in range(200):
            clock.t += 0.033
            view.update()
        self.assertFalse(view.update())

    def test_tap_stops_inertia(self):
        clock = Clock()
        view = self.make_list(50, clock)
        for _ in range(3):
            clock.t += 0.016
            view.on_drag(-10)
        view.on_tap(10, HEADER_H + 5)
        offset = view.offset
        clock.t += 0.2
        view.update()
        self.assertEqual(view.offset, offset)


class UiTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.music = root / "music"
        self.music.mkdir()
        (root / "state").mkdir()
        make_mp3(self.music / "bribri" / "a.mp3", "Alpha", "Artiste A")
        make_mp3(self.music / "toto" / "b.mp3", "Beat It", "Michael Jackson")
        make_mp3(self.music / "toto" / "c.mp3", "Iris", "Goo Goo Dolls")
        config = Config()
        config.paths.music = str(self.music)
        config.paths.state_dir = str(root / "state")
        self.inbox = root / "inbox"
        config.paths.inbox = str(self.inbox)
        self.app = App(config, FakeBackend())
        self.app.library.scan()
        self.app.screens.refresh()
        self.surface = pygame.Surface((240, 320))

    def tap(self, x, y):
        self.app.on_gesture(Event(TAP, x, y))

    def row_y(self, index):
        return HEADER_H + index * ROW_H + ROW_H // 2

    def stack_types(self):
        return [type(s) for s in self.app.screens.stack]

    def back(self):
        self.tap(20, HEADER_H // 2)


class NavigationTests(UiTestCase):

    def test_home_lists_playlists(self):
        self.assertEqual(self.stack_types(), [PlaylistsScreen])
        self.assertEqual([p.name for p in self.app.screens.current.list.items], ["bribri", "toto"])
        self.app.render(self.surface)

    def test_tap_playlist_opens_tracks_and_back_returns(self):
        self.tap(100, self.row_y(1))
        self.assertEqual(self.stack_types(), [PlaylistsScreen, TracksScreen])
        self.assertEqual(self.app.screens.current.title, "toto")
        self.app.render(self.surface)
        self.tap(20, HEADER_H // 2)
        self.assertEqual(self.stack_types(), [PlaylistsScreen])

    def test_play_all_and_track_tap(self):
        self.tap(100, self.row_y(1))
        self.assertIsNone(self.app.current_track)
        self.tap(100, self.row_y(0))
        self.assertEqual(self.app.current_track.title, "Beat It")
        self.assertEqual(self.stack_types()[-1], NowPlayingScreen)
        self.back()
        self.tap(100, self.row_y(2))
        self.assertEqual(self.app.current_track.title, "Iris")
        self.assertEqual([t.title for t in self.app.queue], ["Beat It", "Iris"])

    def test_miniplayer_appears_and_toggles_pause(self):
        self.assertFalse(self.app.screens.mini_visible())
        full = self.app.screens.body_rect().height
        self.tap(100, self.row_y(1))
        self.tap(100, self.row_y(0))
        self.assertFalse(self.app.screens.mini_visible())
        self.back()
        self.assertTrue(self.app.screens.mini_visible())
        self.assertEqual(self.app.screens.body_rect().height, full - MINIPLAYER_H)
        self.app.render(self.surface)
        self.assertFalse(self.app.paused)
        self.tap(230, 320 - MINIPLAYER_H // 2)
        self.assertTrue(self.app.paused)

    def test_drag_scrolls_without_changing_screen(self):
        make_mp3(self.music / "toto" / "d.mp3", "Dune")
        make_mp3(self.music / "toto" / "e.mp3", "Echo")
        make_mp3(self.music / "toto" / "f.mp3", "Fuji")
        self.app.library.scan()
        self.tap(100, self.row_y(1))
        screen = self.app.screens.current
        screen.refresh()
        self.app.on_gesture(Event(DRAG, 100, 100, dy=-ROW_H))
        self.assertEqual(screen.list.offset, ROW_H)
        self.assertEqual(self.stack_types(), [PlaylistsScreen, TracksScreen])

    def test_library_change_keeps_scroll_and_pops_removed_playlist(self):
        for name in "defghij":
            make_mp3(self.music / "toto" / f"{name}.mp3", f"Titre {name}")
        self.app.library.scan()
        self.tap(100, self.row_y(1))
        screen = self.app.screens.current
        self.app.on_gesture(Event(DRAG, 100, 100, dy=-ROW_H))
        offset = screen.list.offset
        make_mp3(self.music / "toto" / "z.mp3", "Zèbre")
        self.app.library.scan()
        self.app.screens.refresh()
        self.assertEqual(screen.list.offset, offset)
        self.assertEqual(len(screen.list.items), 1 + 10 + 0)
        for f in (self.music / "toto").iterdir():
            f.unlink()
        (self.music / "toto").rmdir()
        self.app.library.scan()
        self.app.screens.refresh()
        self.assertEqual(self.stack_types(), [PlaylistsScreen])

    def test_empty_library_renders_message(self):
        config = Config()
        config.paths.music = str(self.music / "vide")
        config.paths.state_dir = str(self.music / "vide")
        app = App(config, FakeBackend())
        app.library.scan()
        app.screens.refresh()
        app.render(self.surface)
        self.assertEqual(app.screens.current.list.items, [])


class ConversionProgressTests(UiTestCase):
    def set_status(self, data):
        path = Path(self.app.config.paths.state_dir) / "converter.json"
        path.write_text(json.dumps(data))
        self.app.library.scan()
        self.app.screens.refresh()
        self.app.dirty = False
        self.app.conversion._last_check = float("-inf")  # lecture immédiate
        self.app.update()

    def test_banner_shifts_the_list_and_disappears(self):
        home = self.app.screens.current
        self.assertEqual(home.list.rect.top, HEADER_H)
        self.set_status({"state": "converting", "playlist": "toto", "done": 2, "total": 5})
        self.assertTrue(self.app.dirty)
        self.app.render(self.surface)
        self.assertEqual(home.list.rect.top, HEADER_H + 40)
        self.assertEqual(self.app.conversion.banner.text, "⟳ toto : 2 / 5")
        self.assertTrue(self.app.library.get("toto").converting)
        self.set_status({"state": "idle"})
        self.app.render(self.surface)
        self.assertEqual(home.list.rect.top, HEADER_H)

    def test_new_playlist_without_track_is_greyed_and_not_tappable(self):
        (self.music / "nouvelle").mkdir()
        self.set_status({"state": "converting", "playlist": "nouvelle", "done": 0, "total": 3})
        home = self.app.screens.current
        self.app.render(self.surface)
        names = [p.name for p in home.list.items]
        self.assertEqual(names, ["bribri", "nouvelle", "toto"])
        self.tap(100, HEADER_H + 40 + ROW_H + ROW_H // 2)
        self.assertEqual(self.stack_types(), [PlaylistsScreen])
        self.tap(100, HEADER_H + 40 + ROW_H // 2)
        self.assertEqual(self.stack_types(), [PlaylistsScreen, TracksScreen])

    def test_converting_playlist_with_tracks_stays_playable(self):
        self.set_status({"state": "converting", "playlist": "toto", "done": 1, "total": 5})
        self.app.render(self.surface)
        self.tap(100, HEADER_H + 40 + ROW_H + ROW_H // 2)
        self.assertEqual(self.stack_types(), [PlaylistsScreen, TracksScreen])
        self.assertEqual(self.app.screens.current.playlist_name, "toto")

    def test_notification_is_drawn_except_on_now_playing(self):
        self.app.update()
        self.set_status({"state": "idle", "last_result": {
            "playlist": "toto", "added": 3, "failed": 1, "finished": "2026-11-12T14:02:00"}})
        self.app.conversion.notification = "toto est prête ! 3 nouvelles chansons"
        self.app.render(self.surface)
        accent = [self.surface.get_at((x, 300)) for x in range(0, 240)]
        self.assertTrue(any(tuple(c)[:3] == theme.ACCENT for c in accent))
        self.app.play(self.app.library.get("toto").tracks, 0, "toto")
        self.app.open_now_playing()
        self.app.render(self.surface)
        self.assertEqual(self.app.screens.current.show_notifications, False)


class NowPlayingTests(UiTestCase):
    PLAY = (120, 232)
    PREVIOUS = (36, 232)
    NEXT = (204, 232)
    VOLUME_DOWN = (36, 292)
    VOLUME_UP = (204, 292)

    def start(self):
        self.tap(100, self.row_y(1))
        self.tap(100, self.row_y(0))

    def pixel(self, point):
        self.app.render(self.surface)
        return self.surface.get_at(point)[:3]

    def test_format_time(self):
        self.assertEqual(format_time(0), "0:00")
        self.assertEqual(format_time(72.9), "1:12")
        self.assertEqual(format_time(3599), "59:59")
        self.assertEqual(format_time(3661), "1:01:01")

    def test_wrap_ellipsis_limits_lines(self):
        pygame.font.init()
        font = pygame.font.Font(None, 24)
        text = "un deux trois quatre cinq six sept huit neuf dix onze douze"
        lines = wrap_ellipsis(text, font, 100, 2)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("…"))
        self.assertTrue(all(font.size(line)[0] <= 100 for line in lines))

    def test_playing_a_track_opens_the_screen_once(self):
        self.start()
        self.assertEqual(self.stack_types(), [PlaylistsScreen, TracksScreen, NowPlayingScreen])
        self.app.open_now_playing()
        self.assertEqual(len(self.app.screens.stack), 3)
        screen = self.app.screens.current
        self.assertEqual((screen.title, screen.header_right), ("toto", "1/2"))
        self.assertFalse(self.app.screens.mini_visible())

    def test_back_keeps_playing_and_miniplayer_reopens(self):
        self.start()
        self.tap(20, HEADER_H // 2)
        self.assertEqual(self.stack_types(), [PlaylistsScreen, TracksScreen])
        self.assertTrue(self.app.is_playing)
        self.tap(100, 320 - MINIPLAYER_H // 2)
        self.assertEqual(self.stack_types()[-1], NowPlayingScreen)

    def test_center_button_icon_follows_state(self):
        self.start()
        self.assertTrue(self.app.is_playing)
        # Le centre du bouton : entre les deux barres de ❚❚, sur le triangle de ▶.
        self.assertEqual(self.pixel((120, 232)), theme.SURFACE)
        self.tap(*self.PLAY)
        self.assertTrue(self.app.paused)
        self.app.screens.current.play._pressed_until = 0
        self.assertEqual(self.pixel((120, 232)), theme.ACCENT)
        self.tap(*self.PLAY)
        self.assertTrue(self.app.is_playing)

    def test_buttons_drive_audio(self):
        self.start()
        self.tap(*self.NEXT)
        self.assertEqual(self.app.current_track.title, "Iris")
        self.assertEqual(self.app.screens.current.header_right, "2/2")
        self.tap(*self.PREVIOUS)
        self.assertEqual(self.app.current_track.title, "Beat It")
        volume = self.app.audio.volume
        self.tap(*self.VOLUME_UP)
        self.assertEqual(self.app.audio.volume, volume + self.app.audio.volume_step)
        self.tap(*self.VOLUME_DOWN)
        self.assertEqual(self.app.audio.volume, volume)

    def test_end_of_playlist_shows_done_and_play_icon(self):
        self.start()
        self.tap(*self.NEXT)
        self.tap(*self.NEXT)
        self.assertFalse(self.app.is_playing)
        self.assertTrue(self.app.audio.finished)
        self.app.render(self.surface)
        self.tap(*self.PLAY)
        self.assertTrue(self.app.is_playing)
        self.assertFalse(self.app.audio.finished)

    def test_screen_follows_external_track_change_and_end_of_track(self):
        self.start()
        self.app.dirty = False
        self.app.audio.next()
        self.assertTrue(self.app.dirty)
        self.assertEqual(self.app.screens.current.header_right, "2/2")

    def test_redraw_once_per_second_while_playing(self):
        self.start()
        screen = self.app.screens.current
        self.app.audio.queue[0] = dataclasses.replace(self.app.audio.queue[0], duration=100.0)
        self.app.render(self.surface)
        self.assertFalse(screen.update())
        self.app.audio.backend.pos_ms = 1200
        self.assertTrue(screen.update())
        self.app.render(self.surface)
        self.assertFalse(screen.update())

    def test_screen_closes_when_queue_disappears(self):
        self.start()
        for f in (self.music / "toto").iterdir():
            f.unlink()
        (self.music / "toto").rmdir()
        self.app.library.scan()
        self.app._on_library_change()
        self.assertEqual(self.stack_types(), [PlaylistsScreen])

    def test_render_long_title(self):
        self.start()
        make_mp3(self.music / "long" / "l.mp3", "Un titre extrêmement long qui ne tient pas sur deux lignes " * 3, "A")
        self.app.library.scan()
        self.app.play(self.app.library.get("long").tracks)
        self.app.render(self.surface)


class PhysicalButtonTests(UiTestCase):
    def press(self, name, long=False):
        self.app.handle(Event(BUTTON_LONG if long else BUTTON_SHORT, button=name))

    def test_k1_without_queue_starts_first_playlist(self):
        self.press("k1")
        self.assertTrue(self.app.is_playing)
        self.assertEqual(self.app.current_track.title, "Alpha")

    def test_k1_without_queue_starts_last_playlist(self):
        self.app.audio.remember_playlist("toto")
        self.press("k1")
        self.assertEqual(self.app.current_track.title, "Beat It")

    def test_k1_toggles_pause(self):
        self.press("k1")
        self.press("k1")
        self.assertTrue(self.app.paused)
        self.press("k1")
        self.assertTrue(self.app.is_playing)

    def test_k1_without_music_does_nothing(self):
        for folder in self.music.iterdir():
            for f in folder.iterdir():
                f.unlink()
            folder.rmdir()
        self.app.library.scan()
        self.press("k1")
        self.assertEqual(self.app.queue, [])

    def test_k2_short_next_long_previous(self):
        self.tap(100, self.row_y(1))
        self.tap(100, self.row_y(0))
        self.assertEqual(self.app.current_track.title, "Beat It")
        self.press("k2")
        self.assertEqual(self.app.current_track.title, "Iris")
        self.app.audio.backend.pos_ms = 0
        self.press("k2", long=True)
        self.assertEqual(self.app.current_track.title, "Beat It")

    def test_k3_short_only_redraws_and_long_requests_shutdown(self):
        self.app.dirty = False
        self.press("k3")
        self.assertTrue(self.app.dirty)
        self.press("k3", long=True)
        self.assertEqual(self.stack_types(), [PlaylistsScreen, ConfirmShutdownScreen])

    def test_tapping_a_playlist_remembers_it(self):
        self.tap(100, self.row_y(1))
        self.tap(100, self.row_y(0))
        self.assertEqual(self.app.audio.last_playlist, "toto")


class ShutdownTests(UiTestCase):
    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.calls = []
        self.app.screens.clock = self.clock
        self.app.screens.header.power._clock = self.clock
        self.app.poweroff = lambda: self.calls.append(
            (self.app.audio.queue, json.loads((Path(self.app.config.paths.state_dir) / "player.json").read_text()))
        )

    def open_confirm(self):
        self.tap(240 - 20, HEADER_H // 2)
        self.assertEqual(self.stack_types(), [PlaylistsScreen, ConfirmShutdownScreen])
        return self.app.screens.current

    def test_power_icon_only_on_home(self):
        self.tap(100, self.row_y(1))
        self.tap(240 - 20, HEADER_H // 2)
        self.assertEqual(self.stack_types(), [PlaylistsScreen, TracksScreen])

    def test_no_returns_and_timeout_returns(self):
        screen = self.open_confirm()
        self.app.render(self.surface)
        self.tap(screen.no.rect.centerx, screen.no.rect.centery)
        self.assertEqual(self.stack_types(), [PlaylistsScreen])
        self.open_confirm()
        self.clock.t += 9
        self.app.screens.on_touch("touch_down", 5, 5)
        self.clock.t += 9
        self.app.screens.update()
        self.assertEqual(self.stack_types(), [PlaylistsScreen, ConfirmShutdownScreen])
        self.clock.t += 2
        self.app.screens.update()
        self.assertEqual(self.stack_types(), [PlaylistsScreen])

    def test_yes_saves_state_then_runs_command_after_goodbye(self):
        self.app.audio.remember_playlist("toto")
        self.app.play(self.app.library.get("toto").tracks, 0, "toto")
        screen = self.open_confirm()
        self.tap(screen.yes.rect.centerx, screen.yes.rect.centery)
        self.assertEqual(self.stack_types(), [PlaylistsScreen, GoodbyeScreen])
        self.app.render(self.surface)
        self.assertEqual(self.calls, [])
        self.clock.t += 2.1
        self.app.screens.update()
        self.app.render(self.surface)
        self.assertEqual(self.calls, [])
        self.app.screens.update()
        queue, state = self.calls[0]
        self.assertEqual(queue, [])
        self.assertEqual(state["last_playlist"], "toto")

    def test_second_k3_long_means_yes_and_buttons_are_ignored_afterwards(self):
        self.app.handle(Event(BUTTON_LONG, button="k3"))
        self.app.handle(Event(BUTTON_LONG, button="k3"))
        self.assertEqual(self.stack_types(), [PlaylistsScreen, GoodbyeScreen])
        self.app.handle(Event(BUTTON_SHORT, button="k1"))
        self.app.handle(Event(BUTTON_LONG, button="k3"))
        self.assertEqual(self.app.queue, [])
        self.assertEqual(self.stack_types(), [PlaylistsScreen, GoodbyeScreen])

    def test_failed_command_returns_to_home_with_message(self):
        def fail():
            raise OSError("refusé")

        self.app.poweroff = fail
        self.app.confirm_shutdown()
        self.clock.t += 2.1
        self.app.screens.update()
        with self.assertLogs("player.main", level="ERROR"):
            self.app.screens.update()
        self.assertEqual(self.stack_types(), [PlaylistsScreen])
        self.assertEqual(self.app.conversion.notification, "Impossible d'éteindre")

    def test_dev_simulation_closes_the_app(self):
        self.app.poweroff = self.app.simulate_poweroff
        with self.assertLogs("player.main", level="WARNING"):
            self.app.power_off()
        self.assertFalse(self.app.running)


if __name__ == "__main__":
    unittest.main()
