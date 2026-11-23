import json
import os
import tempfile
import unittest
from pathlib import Path

from mutagen.id3 import ID3, TIT2, TPE1

from player.library import CHECK_INTERVAL_S, Library, parse_filename

FRAME = bytes([0xFF, 0xFB, 0x90, 0x64]) + bytes(413)  # MPEG1 L3 128 kb/s 44,1 kHz


def make_mp3(path: Path, title: str | None = None, artist: str | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(FRAME * 12)
    if title or artist:
        tags = ID3()
        if title:
            tags.add(TIT2(encoding=3, text=title))
        if artist:
            tags.add(TPE1(encoding=3, text=artist))
        tags.save(path)
    return path


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.music = root / "music"
        self.state = root / "state"
        self.music.mkdir()
        self.state.mkdir()

    def library(self) -> Library:
        return Library(self.music, self.state)

    def test_parse_filename(self):
        self.assertEqual(parse_filename("Beat It [Michael Jackson]"), ("Beat It", "Michael Jackson"))
        self.assertEqual(parse_filename("Song [Live] [Artist]"), ("Song [Live]", "Artist"))
        self.assertEqual(parse_filename("Sans artiste"), ("Sans artiste", ""))

    def test_tags_and_filename_fallback(self):
        make_mp3(self.music / "toto" / "a.mp3", "Titre ID3", "Artiste ID3")
        make_mp3(self.music / "toto" / "Iris [Goo Goo Dolls].mp3")
        playlists = self.library().scan()
        self.assertEqual([p.name for p in playlists], ["toto"])
        by_title = {t.title: t for t in playlists[0].tracks}
        self.assertEqual(by_title["Titre ID3"].artist, "Artiste ID3")
        self.assertEqual(by_title["Iris"].artist, "Goo Goo Dolls")
        self.assertGreater(by_title["Iris"].duration, 0.2)

    def test_ignored_files(self):
        folder = self.music / "toto"
        make_mp3(folder / "ok.mp3")
        make_mp3(folder / ".hidden.mp3")
        make_mp3(folder / "x.temp.mp3")
        (folder / "dl.mp3.part").write_bytes(b"x")
        (folder / "dl.ytdl").write_bytes(b"x")
        (folder / "corrompu.mp3").write_bytes(b"pas du mp3")
        make_mp3(self.music / ".cache" / "z.mp3")
        playlists = self.library().scan()
        self.assertEqual([p.name for p in playlists], ["toto"])
        self.assertEqual([t.path.name for t in playlists[0].tracks], ["ok.mp3"])

    def test_alphabetical_order_ignores_case_and_accents(self):
        folder = self.music / "toto"
        for name in ("zèbre", "Écho", "abc", "Beta"):
            make_mp3(folder / f"{name}.mp3")
        make_mp3(self.music / "Zeta" / "a.mp3")
        make_mp3(self.music / "alpha" / "a.mp3")
        playlists = self.library().scan()
        self.assertEqual([p.name for p in playlists], ["alpha", "toto", "Zeta"])
        titles = [t.title for t in playlists[1].tracks]
        self.assertEqual(titles, ["abc", "Beta", "Écho", "zèbre"])

    def test_manifest_order(self):
        folder = self.music / "toto"
        for name in ("a", "b", "c", "d"):
            make_mp3(folder / f"{name}.mp3")
        manifest = {"tracks": [{"file": "c.mp3"}, {"file": "absent.mp3"}, {"file": "a.mp3"}]}
        (folder / ".tracks.json").write_text(json.dumps(manifest))
        tracks = self.library().scan()[0].tracks
        self.assertEqual([t.path.name for t in tracks], ["c.mp3", "a.mp3", "b.mp3", "d.mp3"])

    def test_converting_flag(self):
        make_mp3(self.music / "toto" / "a.mp3")
        make_mp3(self.music / "bribri" / "a.mp3")
        (self.state / "converter.json").write_text(
            json.dumps({"state": "converting", "playlist": "toto"})
        )
        playlists = {p.name: p for p in self.library().scan()}
        self.assertTrue(playlists["toto"].converting)
        self.assertFalse(playlists["bribri"].converting)

    def test_missing_music_dir(self):
        lib = Library(self.music / "absent", self.state)
        self.assertEqual(lib.scan(), [])

    def test_poll_detects_changes_and_notifies(self):
        folder = self.music / "toto"
        make_mp3(folder / "a.mp3")
        lib = self.library()
        lib.scan()
        notified = []
        lib.on_change(lambda: notified.append(1))

        base = 1000.0
        lib._last_check = base
        self.assertFalse(lib.poll(base + CHECK_INTERVAL_S))  # rien n'a changé

        make_mp3(folder / "b.mp3")
        self.assertFalse(lib.poll(base + CHECK_INTERVAL_S + 1))  # trop tôt
        self.assertTrue(lib.poll(base + 2 * CHECK_INTERVAL_S + 1))
        self.assertEqual(len(lib.get("toto").tracks), 2)
        self.assertEqual(len(notified), 1)

        (folder / "a.mp3").unlink()
        self.assertTrue(lib.poll(base + 3 * CHECK_INTERVAL_S + 2))
        self.assertEqual([t.path.name for t in lib.get("toto").tracks], ["b.mp3"])

        make_mp3(self.music / "bribri" / "a.mp3")
        self.assertTrue(lib.poll(base + 4 * CHECK_INTERVAL_S + 3))
        self.assertIsNotNone(lib.get("bribri"))

    def test_metadata_cached_until_mtime_changes(self):
        path = make_mp3(self.music / "toto" / "a.mp3", "Ancien", "X")
        lib = self.library()
        first = lib.scan()[0].tracks[0]
        self.assertIs(lib.scan()[0].tracks[0], first)
        make_mp3(path, "Nouveau", "X")
        st = path.stat()
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
        self.assertEqual(lib.scan()[0].tracks[0].title, "Nouveau")


if __name__ == "__main__":
    unittest.main()
