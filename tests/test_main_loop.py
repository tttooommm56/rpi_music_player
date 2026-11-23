import queue
import threading
import unittest

try:
    import pygame
except ImportError:
    raise unittest.SkipTest("pygame requis")

from player.config import Config
from player.input import QUIT, TOUCH_DOWN, Event
from player.main import App, run_loop, show_splash


def FakeSurface():
    return pygame.Surface((240, 320))


class FakeDisplay:
    def __init__(self):
        self.shown = 0

    def show(self, surface):
        self.shown += 1

    def poll_events(self, events):
        pass


class MainLoopTests(unittest.TestCase):
    def test_render_only_when_dirty(self):
        app = App(Config())
        display = FakeDisplay()
        events = queue.Queue()
        ticks = []

        def tick():
            ticks.append(1)
            if len(ticks) == 3:
                app.running = False

        run_loop(app, display, FakeSurface(), events, threading.Event(), tick)
        self.assertEqual(display.shown, 1)
        self.assertEqual(len(ticks), 3)

    def test_quit_event_stops_loop(self):
        app = App(Config())
        events = queue.Queue()
        events.put(Event(TOUCH_DOWN, 1, 2))
        events.put(Event(QUIT))
        run_loop(app, FakeDisplay(), FakeSurface(), events, threading.Event(), lambda: None)
        self.assertFalse(app.running)

    def test_stop_flag_stops_loop(self):
        stop = threading.Event()
        stop.set()
        run_loop(App(Config()), FakeDisplay(), FakeSurface(), queue.Queue(), stop, lambda: self.fail())

    def test_shutdown_hooks_run_in_reverse_and_survive_errors(self):
        app = App(Config())
        order = []
        app.on_shutdown(lambda: order.append("a"))
        app.on_shutdown(lambda: 1 / 0)
        app.on_shutdown(lambda: order.append("c"))
        with self.assertLogs("player.main", level="ERROR"):
            app.shutdown()
        self.assertEqual(order, ["c", "a"])

    def test_splash_is_displayed(self):
        display = FakeDisplay()
        canvas = FakeSurface()
        show_splash(display, canvas)
        self.assertEqual(display.shown, 1)


if __name__ == "__main__":
    unittest.main()
