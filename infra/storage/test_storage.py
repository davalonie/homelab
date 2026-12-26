"""Pruebas locales. Compose solo interpreta ejemplos aislados, sin hablar con el motor."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from uuid import UUID

from render import cleanup_guard, path, render

ROOT = Path(__file__).resolve().parents[2]
MOUNT = Path("/srv/test-volume")
UUID_TEST = UUID(int=1)
ENV = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}


class Storage(unittest.TestCase):
    def config(self, project, *overlays, **values):
        with tempfile.TemporaryDirectory() as tmp:
            stack = ROOT / "stacks" / project
            for file in stack.glob("compose*.yaml"):
                shutil.copyfile(file, Path(tmp) / file.name)
            args = ["docker", "compose", "--env-file", "/dev/null", "-f", "compose.yaml"]
            for name in overlays:
                args.extend(["-f", f"compose.{name}.yaml"])
            cmd = subprocess.run(
                args + ["-f", "compose.hdd.yaml", "config", "--format", "json"],
                cwd=tmp, env={**ENV, **values}, text=True, capture_output=True, check=True
            )
            return json.loads(cmd.stdout)["services"]

    def bind(self, service, target, source, ro=False):
        volume, = [v for v in service["volumes"] if v["target"] == target]
        self.assertEqual(volume["type"], "bind")
        self.assertEqual(volume["source"], source)
        # Compose 2.40 omite este campo al serializar false. Compose 5 lo escribe.
        self.assertIs(volume["bind"].get("create_host_path", False), False)
        self.assertEqual(volume.get("read_only", False), ro)

    def test_media(self):
        services = self.config("media", "sin-vpn", "intel", MEDIA_DATA_DIR="/test/media",
                               JELLYFIN_RENDER_GID="123", COMPOSE_PROFILES="flaresolverr")
        for app in ("radarr", "sonarr"):
            self.bind(services[app], "/data", "/test/media")
        self.bind(services["qbittorrent"], "/data/torrents", "/test/media/torrents")
        self.bind(services["jellyfin"], "/data/library", "/test/media/library", True)
        self.bind(services["bazarr"], "/data/library", "/test/media/library")
        self.assertFalse(services["qbittorrent"].get("network_mode"))
        self.assertTrue(services["jellyfin"]["devices"])
        for app in ("seerr", "prowlarr", "flaresolverr"):
            self.assertEqual(services[app]["restart"], "unless-stopped")
        for app in ("jellyfin", "sonarr", "radarr", "bazarr", "qbittorrent"):
            self.assertEqual(services[app]["restart"], "on-failure:5")

    def test_music(self):
        services = self.config("music", "authentik", MUSIC_DIR="/test/music",
                               MUSIC_RUNTIME_DIR="/test/local", MUSIC_PROXY_IP="192.0.2.2",
                               MUSIC_LIBRARY_SUBNET="192.0.2.0/28", MUSIC_LIBRARY_IP_RANGE="192.0.2.8/29",
                               MUSIC_OIDC_ISSUER="https://login.example.org", MUSIC_OIDC_CLIENT_ID="demo",
                               MUSIC_PUBLIC_ORIGIN="https://music.example.org")
        self.bind(services["init"], "/srv/music", "/test/music")
        self.bind(services["music"], "/music", "/test/music")
        self.bind(services["navidrome"], "/music", "/test/music", True)
        self.assertEqual(services["init"]["restart"], "no")
        self.assertEqual(services["convert"]["restart"], "no")
        for app in ("music", "navidrome"):
            self.assertEqual(services[app]["restart"], "on-failure:5")
        self.assertTrue(services["music"]["secrets"])
        self.assertIn("/test/local/data", [v["source"] for v in services["music"]["volumes"]])

    def test_immich(self):
        services = self.config("immich", UPLOAD_LOCATION="/test/immich", DB_PASSWORD="example",
                               THUMB_LOCATION="/test/thumbs", PROFILE_LOCATION="/test/profile",
                               DB_DATA_LOCATION="/test/db", SERVER_CACHE_LOCATION="/test/cache")
        server = services["immich-server"]
        self.bind(server, "/data", "/test/immich")
        self.bind(server, "/cache", "/test/cache")
        ml = services["immich-machine-learning"]
        self.assertEqual([(v["type"], v["source"], v["target"]) for v in ml["volumes"]],
                         [("volume", "model-cache", "/cache")])
        self.assertEqual(server["image"].split(":")[1], ml["image"].split(":")[1])
        self.assertNotIn("-upgrade", services["database"]["image"])
        for name in ("thumbs", "profile"):
            self.bind(server, f"/data/{name}", f"/test/{name}")
        self.bind(services["database"], "/var/lib/postgresql/data", "/test/db")
        self.assertEqual(server["restart"], "on-failure:5")

    def test_missing_paths(self):
        for project in ("music", "media", "immich"):
            with self.subTest(project=project), self.assertRaises(subprocess.CalledProcessError):
                self.config(project, DB_PASSWORD="example")

    def test_unmounted_directory_blocks_start_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            mount = Path(tmp)
            for directory in ("library/movies", "library/tv", "torrents/movies", "torrents/tv"):
                (mount / "media" / directory).mkdir(parents=True)
            service = render("media", Path("/srv/stacks"), mount, UUID_TEST)
            guard = cleanup_guard(mount, UUID_TEST)
            first = next(line for line in service.splitlines() if line.startswith("ExecStartPre="))
            check = first.split("=", 1)[1]
            self.assertIn(f"ExecCondition={check}\n", guard)
            self.assertIn(f"-M {mount} -S UUID={UUID_TEST} -t ext4 -O rw", check)
            result = subprocess.run(check.split(), capture_output=True)
            self.assertEqual(result.returncode, 1)

    def test_invalid_unit_paths(self):
        for value in ("/", "relative", "/mnt/../etc", "/mnt/%i", "/mnt/split\nExecStart=/bin/true"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                path(value)

    def test_units(self):
        with tempfile.TemporaryDirectory() as tmp:
            unit = subprocess.check_output(["systemd-escape", "-p", "--suffix=mount", str(MOUNT)],
                                           text=True).strip()
            mount = Path(tmp) / unit
            mount.write_text(f"[Mount]\nWhat=/dev/null\nWhere={MOUNT}\nType=ext4\n")
            for project in ("music", "media", "immich"):
                service = Path(tmp) / f"homelab-{project}.service"
                text = render(project, Path("/srv/stacks"), MOUNT, UUID_TEST, Path("/srv/fast"))
                self.assertIn(f"BindsTo={unit}", text)
                self.assertIn(f"WantedBy={unit}", text)
                self.assertIn(f"UUID={UUID_TEST}", text)
                service.write_text(text)
                subprocess.run(["systemd-analyze", "verify", mount, service], check=True)
        self.assertIn("is-active homelab-media.service", cleanup_guard(MOUNT, UUID_TEST))
        self.assertEqual(path(str(MOUNT)), MOUNT)


if __name__ == "__main__":
    unittest.main()
