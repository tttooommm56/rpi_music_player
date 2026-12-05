import json
import tempfile
import unittest
from pathlib import Path

from converter.inbox import (
    InboxFile,
    StabilityTracker,
    playlist_name,
    sanitize_name,
    split_latest,
)
from converter.service import CONVERTING, DONE, ERROR, IDLE, REJECTED, RETRY, SKIPPED, WAITING_NETWORK, Converter
from converter.sync import compute_sync, load_manifest, remove_from_archive
from converter.playlist_to_mp3 import Track, read_tracks

HEADER = "PlaylistName,MediaId,Title,Artists\n"
IDS = ["AAAAAAAAAA1", "AAAAAAAAAA2", "AAAAAAAAAA3", "AAAAAAAAAA4"]


def csv_text(ids, playlist="toto"):
    return HEADER + "".join(f"{playlist},{i},Titre {i[-1]},Artiste\n" for i in ids)


def item(name, size=10, mtime=1):
    return InboxFile(Path(name), size, mtime)


class InboxTests(unittest.TestCase):
    def test_playlist_name_from_filename(self):
        self.assertEqual(playlist_name(Path("RMPlaylist_Ma Liste_20261112135413.csv")), "Ma Liste")

    def test_playlist_name_from_column_then_stem(self):
        with tempfile.TemporaryDirectory() as tmp:
            col = Path(tmp) / "export.csv"
            col.write_text(csv_text(IDS[:1], "Rock/Pop"), encoding="utf-8")
            self.assertEqual(playlist_name(col), "Rock_Pop")
            bare = Path(tmp) / "autre.csv"
            bare.write_text("MediaId\nAAAAAAAAAA1\n", encoding="utf-8")
            self.assertEqual(playlist_name(bare), "autre")

    def test_sanitize(self):
        self.assertEqual(sanitize_name('..a:b*c. '), "a_b_c")
        self.assertEqual(sanitize_name("..."), "playlist")

    def test_stability_needs_two_identical_scans(self):
        tracker = StabilityTracker()
        self.assertEqual(tracker.update([item("a.csv", 10)]), [])
        self.assertEqual(tracker.update([item("a.csv", 20)]), [])  # taille changée
        self.assertEqual(len(tracker.update([item("a.csv", 20)])), 1)
        self.assertEqual(tracker.update([item("a.csv", 20, mtime=2)]), [])  # mtime changé

    def test_split_latest_keeps_newest_per_playlist(self):
        old = item("RMPlaylist_toto_20260101000000.csv", mtime=5)
        new = item("RMPlaylist_toto_20260201000000.csv", mtime=3)
        other = item("RMPlaylist_bribri_20260101000000.csv", mtime=4)
        keep, superseded = split_latest([old, new, other])
        self.assertEqual(keep, [new, other])
        self.assertEqual(superseded, [old])


class ReadTracksTests(unittest.TestCase):
    def test_reads_csv_with_youtube_video_id_and_singular_artist_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "playlist.csv"
            path.write_text(
                "Title,Artist,Album,YouTube Video ID\n"
                '"Message In A Bottle","The Police","",WMl1xKJeuuQ\n'
                '"A Sky Full of Stars","","",KWuyx6yZ21U\n',
                encoding="utf-8",
            )
            self.assertEqual(
                read_tracks(path),
                [
                    Track("WMl1xKJeuuQ", "Message In A Bottle", "The Police"),
                    Track("KWuyx6yZ21U", "A Sky Full of Stars", ""),
                ],
            )

    def test_reads_extended_m3u_titles_and_youtube_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "playlist.m3u"
            path.write_text(
                "#EXTM3U\n"
                "#EXTINF:-1,The Police - Message In A Bottle\n"
                "https://youtube.com/watch?v=WMl1xKJeuuQ\n"
                "#EXTINF:268, - A Sky Full of Stars\n"
                "https://youtube.com/watch?v=KWuyx6yZ21U\n",
                encoding="utf-8",
            )
            self.assertEqual(
                read_tracks(path),
                [
                    Track("WMl1xKJeuuQ", "Message In A Bottle", "The Police"),
                    Track("KWuyx6yZ21U", "A Sky Full of Stars", ""),
                ],
            )


class SyncTests(unittest.TestCase):
    def test_compute_sync(self):
        tracks = [Track(i, f"T{i}", "") for i in (IDS[2], IDS[0], IDS[3])]
        manifest = [
            {"media_id": IDS[0], "file": "a.mp3"},
            {"media_id": IDS[1], "file": "b.mp3"},
            {"media_id": IDS[3], "file": "d.mp3"},  # fichier disparu
        ]
        plan = compute_sync(tracks, manifest, {"a.mp3", "b.mp3"})
        self.assertEqual([t.media_id for t in plan.to_add], [IDS[2], IDS[3]])
        self.assertEqual([e["media_id"] for e in plan.to_remove], [IDS[1]])
        self.assertEqual(list(plan.kept), [IDS[0]])

    def test_remove_from_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / ".downloaded.txt"
            archive.write_text("youtube AAA\nyoutube BBB\n", encoding="utf-8")
            remove_from_archive(Path(tmp), {"AAA"})
            self.assertEqual(archive.read_text(), "youtube BBB\n")


class ConverterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.inbox, self.music, self.state = root / "inbox", root / "music", root / "state"
        self.inbox.mkdir()
        self.network = True
        self.fail_ids: set[str] = set()
        self.downloaded: list[str] = []
        self.converter = Converter(
            self.inbox, self.music, self.state,
            download=self.fake_download,
            network_check=lambda: self.network,
            tools_check=lambda: True,
        )

    def fake_download(self, track, output_dir, bitrate, overwrite=False):
        if track.media_id in self.fail_ids:
            return None
        self.downloaded.append(track.media_id)
        path = output_dir / f"{track.title} [{track.artists}].mp3"
        path.write_bytes(b"mp3")
        with (output_dir / ".downloaded.txt").open("a", encoding="utf-8") as fh:
            fh.write(f"youtube {track.media_id}\n")
        return path

    def drop(self, ids, stamp="20261112135413", playlist="toto"):
        path = self.inbox / f"RMPlaylist_{playlist}_{stamp}.csv"
        path.write_text(csv_text(ids, playlist), encoding="utf-8")
        return path

    def process(self, path):
        st = path.stat()
        return self.converter.process(InboxFile(path, st.st_size, st.st_mtime_ns))

    def status(self):
        return json.loads((self.state / "converter.json").read_text(encoding="utf-8"))

    def test_creates_playlist_and_manifest(self):
        csv_file = self.drop(IDS[:3])
        self.assertEqual(self.process(csv_file), DONE)
        manifest = load_manifest(self.music / "toto")
        self.assertEqual([e["media_id"] for e in manifest], IDS[:3])
        self.assertEqual(len(list((self.music / "toto").glob("*.mp3"))), 3)
        self.assertFalse(csv_file.exists())
        self.assertTrue((self.inbox / "processed" / csv_file.name).exists())
        status = self.status()
        self.assertEqual(status["state"], IDLE)
        self.assertEqual(status["last_result"]["added"], 3)

    def test_resync_adds_one_and_removes_one(self):
        self.process(self.drop(IDS[:3], "20261112135413"))
        self.downloaded.clear()
        new = self.drop([IDS[2], IDS[0], IDS[3]], "20261113000000")
        self.assertEqual(self.process(new), DONE)
        self.assertEqual(self.downloaded, [IDS[3]])
        folder = self.music / "toto"
        self.assertEqual(len(list(folder.glob("*.mp3"))), 3)
        self.assertEqual([e["media_id"] for e in load_manifest(folder)], [IDS[2], IDS[0], IDS[3]])
        self.assertNotIn(IDS[1], (folder / ".downloaded.txt").read_text())
        result = self.status()["last_result"]
        self.assertEqual((result["added"], result["removed"]), (1, 1))
        self.assertEqual(len(list((self.inbox / "processed").glob("*.csv"))), 1)

    def test_failed_track_counted_and_csv_still_processed(self):
        self.fail_ids = {IDS[1]}
        csv_file = self.drop(IDS[:3])
        self.assertEqual(self.process(csv_file), DONE)
        self.assertEqual(self.status()["last_result"]["failed"], 1)
        self.assertEqual(len(load_manifest(self.music / "toto")), 2)
        self.assertTrue((self.inbox / "processed" / csv_file.name).exists())

    def test_invalid_csv_goes_to_errors(self):
        bad = self.inbox / "RMPlaylist_toto_20261112135413.csv"
        bad.write_text("Titre\nfoo\n", encoding="utf-8")
        self.assertEqual(self.process(bad), REJECTED)
        self.assertTrue((self.inbox / "errors" / bad.name).exists())
        log = (self.inbox / "errors" / f"{bad.name}.log").read_text(encoding="utf-8")
        self.assertIn("MediaId", log)
        self.assertEqual(self.status()["state"], ERROR)

    def test_no_network_keeps_csv(self):
        self.network = False
        csv_file = self.drop(IDS[:2])
        self.assertEqual(self.process(csv_file), RETRY)
        self.assertTrue(csv_file.exists())
        self.assertEqual(self.status()["state"], WAITING_NETWORK)
        self.assertEqual(self.downloaded, [])

    def test_network_lost_midway_then_resume(self):
        self.fail_ids = {IDS[1]}
        original_download = self.converter._download

        def drop_network(track, *args, **kwargs):
            result = original_download(track, *args, **kwargs)
            if result is None:
                self.network = False
            return result

        self.converter._download = drop_network
        csv_file = self.drop(IDS[:3])
        self.assertEqual(self.process(csv_file), RETRY)
        self.assertTrue(csv_file.exists())
        self.assertEqual([e["media_id"] for e in load_manifest(self.music / "toto")], [IDS[0]])

        self.network, self.fail_ids = True, set()
        self.downloaded.clear()
        self.assertEqual(self.process(csv_file), DONE)
        self.assertEqual(self.downloaded, IDS[1:3])  # IDS[0] n'est pas retéléchargé

    def test_deleting_marker_blocks_processing(self):
        (self.music / "toto").mkdir(parents=True)
        (self.music / "toto" / ".deleting").touch()
        csv_file = self.drop(IDS[:2])
        self.assertEqual(self.process(csv_file), SKIPPED)
        self.assertTrue(csv_file.exists())
        self.assertEqual(self.downloaded, [])

    def test_progress_status_during_conversion(self):
        seen = []

        def spy(track, output_dir, bitrate, overwrite=False):
            seen.append(self.status())
            return self.fake_download(track, output_dir, bitrate, overwrite)

        self.converter._download = spy
        self.process(self.drop(IDS[:3]))
        self.assertEqual([(s["state"], s["done"], s["total"]) for s in seen], [(CONVERTING, i, 3) for i in range(3)])
        self.assertEqual(seen[1]["current_title"], "Titre 2")

    def test_tick_waits_for_stability_and_archives_superseded(self):
        old = self.drop(IDS[:2], "20260101000000")
        new = self.drop(IDS[:3], "20260201000000")
        self.assertEqual(self.converter.tick(), 5.0)  # première observation : rien n'est traité
        self.assertEqual(self.downloaded, [])
        self.converter.tick()
        self.assertTrue((self.inbox / "archived" / old.name).exists())
        self.assertTrue((self.inbox / "processed" / new.name).exists())
        self.assertEqual(len(self.downloaded), 3)

    def test_tick_imports_and_archives_m3u_playlist(self):
        path = self.inbox / "rock.m3u"
        path.write_text(
            "#EXTM3U\n"
            "#EXTINF:-1,The Police - Message In A Bottle\n"
            "https://youtube.com/watch?v=WMl1xKJeuuQ\n",
            encoding="utf-8",
        )
        self.assertEqual(self.converter.tick(), 5.0)
        self.converter.tick()
        self.assertEqual(self.downloaded, ["WMl1xKJeuuQ"])
        self.assertTrue((self.inbox / "processed" / path.name).exists())
        self.assertEqual(
            load_manifest(self.music / "rock")[0]["title"], "Message In A Bottle"
        )


if __name__ == "__main__":
    unittest.main()
