"""Publica el montaje y la salud de un HDD USB para el lector textfile."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time
from uuid import UUID

OUT = Path("/var/lib/prometheus/node-exporter")
ATTRIBUTES = {4: "start_stop_count", 5: "reallocated_sectors", 12: "power_cycles",
              193: "load_cycles", 197: "pending_sectors", 198: "uncorrectable_sectors",
              199: "crc_errors"}


def config(data):
    mount = data["mount"]
    if mount.startswith("//") or mount == "/" or not re.fullmatch(r"/[a-zA-Z0-9._/-]+", mount) or ".." in Path(mount).parts or str(Path(mount)) != mount:
        raise ValueError("Punto de montaje inválido")
    if not re.fullmatch(r"0x[0-9a-f]{16}", data["wwn"]):
        raise ValueError("WWN inválido")
    disk = Path("/dev/disk/by-id/wwn-" + data["wwn"])
    return disk, Path("/dev/disk/by-uuid") / str(UUID(data["uuid"])), mount


def mounted(lines, mount, dev):
    """Estado del montaje de la VM, sin el remonte de solo lectura de systemd."""
    matches = []
    for line in lines:
        left, right = line.split(" - ", 1)
        fields, fs = left.split(), right.split()
        if fields[4] == mount:
            if fields[2] != dev or fields[3] != "/" or fs[0] != "ext4":
                return 0
            matches.append(all("rw" in options.split(",") for options in (fields[5], fs[2])))
    if len(matches) != 1:
        return 0
    return 1 if matches[0] else 2


def filesystem(disk, part, mount):
    result = {"mount_state": 0, "present": int(disk.exists())}
    if not result["present"]:
        return result
    name = disk.resolve(strict=True).name
    if not re.fullmatch("sd[a-z]+", name):
        raise ValueError("Dispositivo inesperado")
    result["device_info"] = name
    if not part.exists():
        return result
    p = part.stat()
    if not stat.S_ISBLK(p.st_mode):
        return result
    dev = f"{os.major(p.st_rdev)}:{os.minor(p.st_rdev)}"
    block = Path("/sys/dev/block", dev).resolve(strict=True)
    if block.parent.name != name:
        return result
    with open("/proc/1/mountinfo") as info:
        state = mounted(info, mount, dev)
    if not state:
        return result
    fd = os.open(mount, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if os.fstat(fd).st_dev != p.st_rdev:
            return result
        usage = os.fstatvfs(fd)
    finally:
        os.close(fd)
    result.update(mount_state=state, size_bytes=usage.f_blocks * usage.f_frsize,
                  avail_bytes=usage.f_bavail * usage.f_frsize,
                  used_bytes=(usage.f_blocks - usage.f_bfree) * usage.f_frsize)
    errors = Path("/sys/fs/ext4", block.name, "errors_count")
    if errors.exists():
        result["ext4_errors"] = int(errors.read_text())
    return result


def decode_smart(code, data):
    if code == 3:
        return {"standby": 1}
    if code < 0 or code & 3:
        raise ValueError("No se pudo determinar el estado SMART")
    fields = {"standby": 0, "healthy": int(data["smart_status"]["passed"] and not code & 8)}
    table = {a["id"]: a["raw"]["value"] for a in data["ata_smart_attributes"]["table"]}
    for key, name in ATTRIBUTES.items():
        fields[name] = int(table[key])
    fields["temperature_celsius"] = int(data["temperature"]["current"])
    fields["power_on_hours"] = int(data["power_on_time"]["hours"])
    tests = data.get("ata_smart_self_test_log", {}).get("standard", {}).get("table", [])
    if tests:
        status = tests[0]["status"]["value"] >> 4
        fields["selftest_status"] = status
        fields["selftest_age_hours"] = max(0, fields["power_on_hours"] - tests[0]["lifetime_hours"])
    if code & 4:
        fields["smart_success"] = 0
    return fields


def smart(disk, *_):
    if not disk.exists():
        raise FileNotFoundError
    proc = subprocess.run(["/usr/sbin/smartctl", "-d", "sat", "-n", "standby,3,5", "-j",
                           "-H", "-A", "-l", "selftest", str(disk)],
                          capture_output=True, timeout=20)
    return decode_smart(proc.returncode, json.loads(proc.stdout))


def publish(path, values):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as out:
        for name, value in sorted(values.items()):
            if name == "device_info":
                out.write('homelab_hdd_device_info{device="' + value + '"} 1\n')
            else:
                out.write(f"homelab_hdd_{name} {int(value)}\n")
        os.fchmod(out.fileno(), 0o640)
    os.replace(out.name, path)


def main(mode):
    collect = {"fs": filesystem, "smart": smart}[mode]
    values = {mode + "_timestamp_seconds": int(time.time()), mode + "_success": 1}
    try:
        values.update(collect(*config(json.loads(Path("/etc/homelab-metricas/hdd.json").read_text()))))
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.TimeoutExpired) as error:
        values[mode + "_success"] = 0
        print("Error de recogida", mode, type(error).__name__, file=sys.stderr)
    publish(OUT / f"homelab_hdd_{mode}.prom", values)


if __name__ == "__main__":
    main(sys.argv[1])
