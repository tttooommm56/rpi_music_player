import itertools
import unittest

from player.config import Touch
from player.input import DRAG, LONG_PRESS, TAP, TOUCH_DOWN, TOUCH_MOVE, TOUCH_UP, Event
from player.input.calibrate import CalibrationError, compute
from player.input.gestures import GestureRecognizer
from player.input.touch import (
    ABS_PRESSURE,
    ABS_X,
    ABS_Y,
    BTN_TOUCH,
    EV_ABS,
    EV_KEY,
    EV_SYN,
    SYN_REPORT,
    TouchState,
    TouchTransform,
)


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class TransformTests(unittest.TestCase):
    RAW = [(0, 0), (4095, 0), (0, 4095), (4095, 4095)]

    def test_all_swap_invert_combinations(self):
        for swap, ix, iy in itertools.product((False, True), repeat=3):
            t = TouchTransform(Touch(swap_xy=swap, invert_x=ix, invert_y=iy), 240, 320)
            for raw in self.RAW:
                rx, ry = (raw[1], raw[0]) if swap else raw
                fx, fy = (1 - rx / 4095 if ix else rx / 4095), (1 - ry / 4095 if iy else ry / 4095)
                self.assertEqual(t.apply(*raw), (round(fx * 239), round(fy * 319)), (swap, ix, iy, raw))

    def test_calibration_and_clamp(self):
        t = TouchTransform(Touch(calibration=[200, 3900, 300, 3800]), 240, 320)
        self.assertEqual(t.apply(200, 300), (0, 0))
        self.assertEqual(t.apply(3900, 3800), (239, 319))
        self.assertEqual(t.apply(-50, 9999), (0, 319))


class TouchStateTests(unittest.TestCase):
    def sync(self, state, **codes):
        out = []
        mapping = {"x": (EV_ABS, ABS_X), "y": (EV_ABS, ABS_Y), "p": (EV_ABS, ABS_PRESSURE),
                   "touch": (EV_KEY, BTN_TOUCH)}
        for key, value in codes.items():
            out += state.feed(*mapping[key], value)
        return out + state.feed(EV_SYN, SYN_REPORT, 0)

    def test_down_move_up(self):
        state = TouchState(None)
        self.assertEqual(self.sync(state, x=10, y=20, touch=1), [Event(TOUCH_DOWN, 10, 20)])
        self.assertEqual(self.sync(state, x=30), [Event(TOUCH_MOVE, 30, 20)])
        self.assertEqual(self.sync(state, x=30), [])
        self.assertEqual(self.sync(state, touch=0), [Event(TOUCH_UP, 30, 20)])

    def test_weak_pressure_filtered(self):
        state = TouchState(None, min_pressure=50)
        self.assertEqual(self.sync(state, x=1, y=2, p=10, touch=1), [])
        self.assertEqual(self.sync(state, p=80), [Event(TOUCH_DOWN, 1, 2)])
        self.assertEqual(self.sync(state, p=5), [Event(TOUCH_UP, 1, 2)])


def press(rec, clock, path, duration):
    """Simule un appui : `path` est la liste des points, répartis sur `duration`."""
    out = list(rec.feed(Event(TOUCH_DOWN, *path[0])))
    for point in path[1:]:
        clock.t += duration / len(path)
        out += rec.feed(Event(TOUCH_MOVE, *point))
    clock.t += duration / len(path)
    out += rec.poll()
    out += rec.feed(Event(TOUCH_UP, *path[-1]))
    return out


class GestureTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.rec = GestureRecognizer(self.clock)

    def test_tap(self):
        out = press(self.rec, self.clock, [(50, 60), (52, 61)], 0.2)
        self.assertEqual(out, [Event(TAP, 50, 60)])

    def test_slow_press_without_move_is_not_a_tap(self):
        self.assertEqual(press(self.rec, self.clock, [(50, 60)], 1.0), [])

    def test_drag_emits_incremental_dy_without_loss(self):
        out = press(self.rec, self.clock, [(50, 100), (50, 110), (50, 130), (50, 150)], 0.4)
        self.assertEqual([e.kind for e in out], [DRAG, DRAG])
        self.assertEqual(sum(e.dy for e in out), 50)  # 100 -> 150, rien de perdu
        self.assertNotIn(TAP, [e.kind for e in out])

    def test_long_press_once(self):
        self.rec.feed(Event(TOUCH_DOWN, 10, 10))
        self.clock.t += 1.0
        self.assertEqual(self.rec.poll(), [])
        self.clock.t += 0.6
        self.assertEqual(self.rec.poll(), [Event(LONG_PRESS, 10, 10)])
        self.assertEqual(self.rec.poll(), [])
        self.assertEqual(self.rec.feed(Event(TOUCH_UP, 10, 10)), [])

    def test_bounce_rejected_then_next_tap_accepted(self):
        self.assertEqual(len(press(self.rec, self.clock, [(5, 5)], 0.05)), 1)
        self.clock.t += 0.1
        self.assertEqual(press(self.rec, self.clock, [(5, 5)], 0.05), [])
        self.clock.t += 0.5
        self.assertEqual(len(press(self.rec, self.clock, [(5, 5)], 0.05)), 1)


class CalibrateTests(unittest.TestCase):
    def raw_points(self, swap, ix, iy, width=240, height=320, m=24):
        t = TouchTransform(Touch(swap_xy=swap, invert_x=ix, invert_y=iy), width, height)
        # Inverse de la transformation : pixel -> brut.
        def inverse(px, py):
            fx, fy = px / (width - 1), py / (height - 1)
            fx, fy = (1 - fx if ix else fx), (1 - fy if iy else fy)
            rx, ry = fx * 4095, fy * 4095
            return (ry, rx) if swap else (rx, ry)
        return [inverse(*p) for p in [(m, m), (width - m, m), (width - m, height - m)]], t

    def test_recovers_settings_for_every_combination(self):
        for swap, ix, iy in itertools.product((False, True), repeat=3):
            raw, _ = self.raw_points(swap, ix, iy)
            res = compute(raw, 240, 320)
            self.assertEqual((res["swap_xy"], res["invert_x"], res["invert_y"]), (swap, ix, iy))
            x_min, x_max, y_min, y_max = res["calibration"]
            self.assertAlmostEqual(x_min, 0, delta=60)
            self.assertAlmostEqual(x_max, 4095, delta=60)
            self.assertAlmostEqual(y_min, 0, delta=60)
            self.assertAlmostEqual(y_max, 4095, delta=60)

    def test_inconsistent_points_rejected(self):
        with self.assertRaises(CalibrationError):
            compute([(100, 100), (100, 100), (100, 100)], 240, 320)


if __name__ == "__main__":
    unittest.main()
