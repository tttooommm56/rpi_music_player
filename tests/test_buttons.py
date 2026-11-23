import unittest

from player.input import BUTTON_LONG, BUTTON_SHORT, Event
from player.input.buttons import PressClassifier


class PressClassifierTests(unittest.TestCase):
    def setUp(self):
        self.c = PressClassifier()

    def test_short_press_emitted_once_on_release(self):
        self.assertEqual(self.c.pressed("k1"), [])
        self.assertEqual(self.c.released("k1"), [Event(BUTTON_SHORT, button="k1")])

    def test_long_press_emitted_on_hold_and_not_on_release(self):
        self.c.pressed("k2")
        self.assertEqual(self.c.held("k2"), [Event(BUTTON_LONG, button="k2")])
        self.assertEqual(self.c.held("k2"), [])
        self.assertEqual(self.c.released("k2"), [])

    def test_bounce_and_stray_events_are_ignored(self):
        self.assertEqual(self.c.released("k3"), [])
        self.assertEqual(self.c.held("k3"), [])
        self.c.pressed("k3")
        self.c.pressed("k3")
        self.assertEqual(len(self.c.released("k3")), 1)
        self.assertEqual(self.c.released("k3"), [])

    def test_buttons_are_independent(self):
        self.c.pressed("k1")
        self.c.pressed("k2")
        self.c.held("k2")
        self.assertEqual(self.c.released("k1"), [Event(BUTTON_SHORT, button="k1")])
        self.assertEqual(self.c.released("k2"), [])


if __name__ == "__main__":
    unittest.main()
