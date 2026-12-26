"""Pruebas del HDD sin acceder a dispositivos físicos."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

import hdd
import vista_hdd as view


def sample(status=0):
    return {"smart_status": {"passed": True}, "temperature": {"current": 32},
            "power_on_time": {"hours": 75},
            "ata_smart_attributes": {"table": [
                {"id": key, "raw": {"value": int(key == 199)}} for key in hdd.ATTRIBUTES]},
            "ata_smart_self_test_log": {"standard": {"table": [
                {"status": {"value": status}, "lifetime_hours": 20}]}}}


class Collector(unittest.TestCase):
    def test_paths(self):
        cfg = {"wwn": "0x" + "0"*16, "uuid": str(UUID(int=1)), "mount": "/media/test"}
        self.assertEqual(hdd.config(cfg)[2], "/media/test")
        for key, value in [("mount", "/"), ("mount", "/media/../etc"), ("wwn", "sdb"), ("uuid", "test")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                hdd.config({**cfg, key: value})

    def test_mount(self):
        row = "20 31 8:33 / /media/test rw,relatime - ext4 /dev/sdc1 rw"
        for lines, result in [([row], 1), ([], 0), ([row, row], 0), ([row.replace("8:33", "8:17")], 0),
                              ([row.replace("rw,", "ro,")], 2), ([row[:-2]+"ro"], 2),
                              ([row.replace("ext4", "vfat")], 0), ([row.replace(" / ", " /sub ")], 0)]:
            with self.subTest(lines=lines):
                self.assertEqual(hdd.mounted(lines, "/media/test", "8:33"), result)

    def test_missing_drive(self):
        with tempfile.TemporaryDirectory() as tmp:
            disk = Path(tmp)/"absent"
            self.assertEqual(hdd.filesystem(disk, disk, tmp), {"mount_state": 0, "present": 0})

    @patch("hdd.subprocess.run")
    def test_standby(self, run):
        run.return_value.returncode = 3
        run.return_value.stdout = b'{}'
        self.assertEqual(hdd.smart(Path(__file__)), {"standby": 1})
        run.assert_called_once()
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("-n")+1], "standby,3,5")
        self.assertEqual(cmd[cmd.index("-d")+1], "sat")
        for status in (1, 2, 5, -1):
            with self.assertRaises(ValueError):
                hdd.decode_smart(status, {})

    def test_health(self):
        data = hdd.decode_smart(0, sample())
        self.assertEqual(data["crc_errors"], 1)
        self.assertEqual(data["selftest_age_hours"], 55)
        self.assertEqual(data["temperature_celsius"], 32)
        self.assertEqual(hdd.decode_smart(8, sample())["healthy"], 0)
        self.assertEqual(hdd.decode_smart(4, sample())["smart_success"], 0)
        self.assertEqual(hdd.decode_smart(128, sample(0x70))["selftest_status"], 7)
        with self.assertRaises(KeyError):
            hdd.decode_smart(0, {})

    def test_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "test.prom"
            hdd.publish(output, hdd.decode_smart(0, sample()))
            self.assertIn("homelab_hdd_temperature_celsius 32", output.read_text())
            hdd.publish(output, {"standby": 1})
            self.assertEqual(output.read_text(), "homelab_hdd_standby 1\n")
            self.assertEqual(output.stat().st_mode & 0o777, 0o640)
            self.assertEqual(list(Path(tmp).iterdir()), [output])


class Views(unittest.TestCase):
    def test_generation(self):
        base, nvme = [json.loads((view.STACK / f).read_bytes())
                      for f in ("grafana/dashboards/discos.json", "opcionales/nvme.json")]
        overview, health = view.build(base, nvme)
        self.assertEqual(overview["panels"][:len(base["panels"])], base["panels"])
        self.assertEqual(view.build(overview, nvme), (overview, health))
        for dashboard in (overview, health):
            cells, ids = set(), set()
            for p in dashboard["panels"]:
                self.assertNotIn(p["id"], ids)
                ids.add(p["id"])
                pos = p["gridPos"]
                self.assertLessEqual(pos["x"]+pos["w"], 24)
                for x in range(pos["x"], pos["x"]+pos["w"]):
                    for y in range(pos["y"], pos["y"]+pos["h"]):
                        self.assertNotIn((x, y), cells)
                        cells.add((x, y))
        self.assertNotIn("nvme_", json.dumps(health["panels"]))
        self.assertIn('and on(job,instance,device)', view.disk_rate("read_bytes"))


if __name__ == "__main__":
    unittest.main()
