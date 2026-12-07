from pathlib import Path
import os
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import limpiar_torrents as limpieza


NOW = 1_800_000_000
DAY = 24 * 3600


def torrent(**changes):
    base = {"hash": "ABC123", "name": "Título", "category": "movies", "progress": 1,
            "completion_on": NOW - 5 * DAY, "private": True, "seeding_time": 5 * DAY,
            "save_path": "/data/torrents/movies"}
    return base | changes


class VerdictTests(unittest.TestCase):
    def test_removes_only_when_library_link_is_gone(self):
        self.assertIsNone(limpieza.verdict(torrent(), {"a.mkv": 1}, set(), NOW))
        self.assertEqual(limpieza.verdict(torrent(), {"a.mkv": 2}, set(), NOW), "sigue en la biblioteca")
        self.assertEqual(limpieza.verdict(torrent(), {"a.mkv": 1, "b.srt": 2}, set(), NOW),
                         "sigue en la biblioteca")

    def test_keeps_private_torrents_until_minimum_seeding(self):
        recent = torrent(completion_on=NOW - 3 * DAY)
        self.assertIn("menos de 96 h", limpieza.verdict(recent, {"a.mkv": 1}, set(), NOW))
        short = torrent(seeding_time=95 * 3600)
        self.assertIn("tracker privado", limpieza.verdict(short, {"a.mkv": 1}, set(), NOW))
        self.assertIsNone(limpieza.verdict(torrent(private=False, seeding_time=0), {"a.mkv": 1}, set(), NOW))

    def test_keeps_pending_foreign_incomplete_or_missing(self):
        self.assertIn("pendiente", limpieza.verdict(torrent(), {"a.mkv": 1}, {"abc123"}, NOW))
        self.assertIn("categoría", limpieza.verdict(torrent(category=""), {"a.mkv": 1}, set(), NOW))
        self.assertIn("incompleta", limpieza.verdict(torrent(progress=0.5), {"a.mkv": 1}, set(), NOW))
        self.assertIn("faltan", limpieza.verdict(torrent(), {"a.mkv": None}, set(), NOW))
        self.assertIn("faltan", limpieza.verdict(torrent(), {}, set(), NOW))


class PathTests(unittest.TestCase):
    def test_maps_container_paths_to_host(self):
        volumes = {"/config": "/srv/config/qbittorrent", "/data/torrents": "/srv/data/torrents"}
        self.assertEqual(limpieza.host_path("/data/torrents/movies/a.mkv", volumes),
                         Path("/srv/data/torrents/movies/a.mkv"))
        self.assertIsNone(limpieza.host_path("/downloads/a.mkv", volumes))
        self.assertIsNone(limpieza.host_path("/data/torrentsx/a.mkv", volumes))

    def test_counts_hard_links(self):
        with tempfile.TemporaryDirectory() as root:
            movies = Path(root, "torrents/movies")
            movies.mkdir(parents=True)
            (movies / "a.mkv").write_bytes(b"x")
            os.link(movies / "a.mkv", Path(root, "a-biblioteca.mkv"))
            volumes = {"/data/torrents": str(Path(root, "torrents"))}
            files = [{"name": "a.mkv"}, {"name": "falta.mkv"}]
            counts = limpieza.link_counts(torrent(), files, volumes)
            self.assertEqual(sorted(counts.values(), key=str), [2, None])


if __name__ == "__main__":
    unittest.main()
