import tempfile
import unittest
from pathlib import Path

try:
    import pygame
except ImportError:
    pygame = None
try:
    import numpy
except ImportError:
    numpy = None

if pygame:
    from player.display import convert
    from player.display.framebuffer import FramebufferDisplay, read_geometry


@unittest.skipUnless(pygame, "pygame requis")
class Rgb565Tests(unittest.TestCase):
    def surface(self):
        s = pygame.Surface((2, 2))
        s.set_at((0, 0), (255, 0, 0))
        s.set_at((1, 0), (0, 255, 0))
        s.set_at((0, 1), (0, 0, 255))
        s.set_at((1, 1), (255, 255, 255))
        return s

    EXPECTED = bytes.fromhex("00f8" "e007" "1f00" "ffff")  # little-endian

    def test_known_pixels_fallback(self):
        self.assertEqual(convert.to_rgb565(self.surface(), use_numpy=False), self.EXPECTED)

    @unittest.skipUnless(numpy, "numpy requis")
    def test_known_pixels_numpy(self):
        self.assertEqual(convert.to_rgb565(self.surface(), use_numpy=True), self.EXPECTED)

    @unittest.skipUnless(numpy, "numpy requis")
    def test_numpy_and_fallback_agree_with_padding(self):
        s = pygame.Surface((3, 2))  # largeur impaire : lignes alignées sur 4 octets
        for x in range(3):
            for y in range(2):
                s.set_at((x, y), (x * 100 + 7, y * 120 + 3, 250 - x * 40))
        a = convert.to_rgb565(s, use_numpy=True)
        b = convert.to_rgb565(s, use_numpy=False)
        self.assertEqual(len(a), 3 * 2 * 2)
        self.assertEqual(a, b)

    def test_bgra(self):
        s = pygame.Surface((1, 1))
        s.set_at((0, 0), (1, 2, 3))
        self.assertEqual(convert.convert(s, 32)[:3], bytes([3, 2, 1]))

    def test_unsupported_depth(self):
        with self.assertRaises(ValueError):
            convert.convert(self.surface(), 8)


@unittest.skipUnless(pygame, "pygame requis")
class RotationTests(unittest.TestCase):
    def test_pixel_origin_for_each_rotation(self):
        canvas = pygame.Surface((240, 320))
        canvas.fill((0, 0, 0))
        canvas.set_at((0, 0), (255, 0, 0))
        # rotation horaire : le coin haut-gauche part vers ...
        expected = {
            0: (0, 0),
            90: (319, 0),      # haut-droite (320x240)
            180: (239, 319),   # bas-droite
            270: (0, 239),     # bas-gauche (320x240)
        }
        for angle, pos in expected.items():
            out = convert.rotate(canvas, angle)
            self.assertEqual(tuple(out.get_at(pos))[:3], (255, 0, 0), angle)

    def test_auto_rotation_for_landscape_framebuffer(self):
        self.assertEqual(convert.total_rotation((240, 320), (320, 240), 0), 90)
        self.assertEqual(convert.total_rotation((240, 320), (240, 320), 0), 0)
        self.assertEqual(convert.total_rotation((240, 320), (320, 240), 270), 0)


@unittest.skipUnless(pygame, "pygame requis")
class FramebufferTests(unittest.TestCase):
    def make_sysfs(self, root, size="240,320", bpp="16", stride=None):
        info = Path(root) / "sys" / "fb1"
        info.mkdir(parents=True)
        (info / "virtual_size").write_text(size + "\n")
        (info / "bits_per_pixel").write_text(bpp + "\n")
        if stride:
            (info / "stride").write_text(stride + "\n")
        return Path(root) / "sys"

    def test_read_geometry(self):
        with tempfile.TemporaryDirectory() as tmp:
            sysfs = self.make_sysfs(tmp, "320,240", "32")
            self.assertEqual(read_geometry("/dev/fb1", sysfs), (320, 240, 32, 1280))

    def test_show_writes_frame_and_clear_blanks(self):
        with tempfile.TemporaryDirectory() as tmp:
            sysfs = self.make_sysfs(tmp, "320,240", "16")
            fb = Path(tmp) / "fb1"
            fb.write_bytes(bytes(320 * 240 * 2))
            display = FramebufferDisplay(str(fb), (240, 320), 0, sysfs)
            canvas = pygame.Surface((240, 320))
            canvas.fill((255, 255, 255))
            display.show(canvas)
            data = fb.read_bytes()
            self.assertEqual(len(data), 320 * 240 * 2)
            self.assertEqual(data, b"\xff" * len(data))
            display.clear()
            display.close()
            self.assertEqual(fb.read_bytes(), bytes(320 * 240 * 2))
            self.assertGreater(display.average_show_ms, 0)


if __name__ == "__main__":
    unittest.main()
