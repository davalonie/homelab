"""Reproduce picos, RAM pequeña y la comparación de invitados en Prometheus aislado."""
import json
import math
from datetime import datetime
from pathlib import Path
import subprocess
import tempfile

from consultas import resolver
from energia import DAY, STACK, STEP, evaluate

BASE = "55b7b3ff39389ff3e3c98f4f3937a85bd856284c"
# Fecha ficticia, misma hora local de invierno y misma fase respecto al paso de 15 s.
PEAK = int(datetime.fromisoformat("2024-01-31T20:29:36+01:00").timestamp())
END = int(datetime.fromisoformat("2024-01-31T21:00:00+01:00").timestamp())
WINDOWS = [(21600, 30), (7 * DAY, 900), (30 * DAY, 3600)]
MIB = 2 ** 20
GIB = 2 ** 30
RAM = {
    "proxy": (round(44.4 * MIB), 512 * MIB),
    "big": (13 * GIB, 24 * GIB),
    "zero": (0, 256 * MIB),
    "missing": (None, 1024 * MIB),
    "docker": (3 * GIB, 8 * GIB),
}
GUESTS = list(RAM) + [f"ct-{n}" for n in range(7)]


def samples(stream):
    def emit(metric, value, ts=END):
        print(metric, value, ts, file=stream)

    history = max(window + step for window, step in WINDOWS)
    times = range(END - history + (PEAK - END) % STEP, END, STEP)
    for sensor in range(1, 8):
        labels = f'job="node",host="proxmox",chip="platform_coretemp_0",sensor="temp{sensor}"'
        # Se genera el mes completo para la CPU global y el núcleo con el pico.
        span = times if sensor in (1, 5) else range(PEAK - STEP, END, STEP)
        for t in span:
            celsius = 85 if t == PEAK and sensor in (1, 5) else 68
            emit(f'node_hwmon_temp_celsius{{{labels}}}', celsius, t)
        if sensor > 1:
            for t in span:
                emit(f'node_hwmon_sensor_label{{{labels},label="Core {sensor - 2}"}}', 1, t)
    for i, name in enumerate(GUESTS + ["template"]):
        keys = f'job="pve",instance="node",id="guest/{i}"'
        kind = "qemu" if name == "docker" else "lxc"
        template = int(name == "template")
        emit(f'pve_guest_info{{{keys},name="{name}",type="{kind}",template="{template}"}}', 1)
        emit(f'pve_cpu_usage_ratio{{{keys}}}', (i + 1) / 100000)
        if name in RAM:
            used, size = RAM[name]
            if used is not None:
                # La VM debe tomar 3 GiB de Debian aunque el hipervisor indique 7.
                emit(f'pve_memory_usage_bytes{{{keys}}}', 7 * GIB if kind == "qemu" else used)
            emit(f'pve_memory_size_bytes{{{keys}}}', size)
    emit('node_memory_MemTotal_bytes{job="node",host="debian"}', 8 * GIB)
    emit('node_memory_MemAvailable_bytes{job="node",host="debian"}', 5 * GIB)
    emit('container_memory_working_set_bytes{job="cadvisor",instance="vm",name="demo-web"}',
         RAM["proxy"][0])
    print("# EOF", file=stream)


def catalog(name, before=False):
    path = Path("grafana/dashboards") / f"{name}.json"
    if before:
        raw = subprocess.check_output(["git", "show", f"{BASE}:stacks/observabilidad/{path}"], cwd=STACK)
    else:
        raw = (STACK / path).read_bytes()
    return {p["id"]: p for p in json.loads(raw)["panels"]}


def target(panels, pid, ref="A"):
    return next(t["expr"] for t in panels[pid]["targets"] if t["refId"] == ref)


def temperatures(batch):
    old, new = catalog("energia", True), catalog("energia")
    for pid in (28, 29, 31, 32, 33):
        assert new[pid]["interval"] == "15s"
    for window, step in WINDOWS:
        when = dict(start=END - window, end=END, step=step)
        for pid, ref in [(28, "A"), (29, "A"), (31, "B")]:
            batch[window, "antes", pid] = dict(query=target(old, pid, ref), **when)
        for kind, panels in {
            "pico": [(28, "B"), (29, "A"), (31, "C")],
            "media": [(28, "A"), (33, "A"), (31, "B")],
        }.items():
            for pid, ref in panels:
                expr = target(new, pid, ref).replace("$__interval", f"{step}s")
                batch[window, kind, pid] = dict(query=expr, **when)
        expr = target(new, 26).replace("$__range", f"{window}s")
        batch[window, "periodo"] = dict(query=expr, time=END)


def check_temperatures(results):
    for window, step in WINDOWS:
        def curve(kind, pid):
            series = results[window, kind, pid]
            if pid in (29, 33):
                assert {s["metric"]["label"] for s in series} == {f"Core {n}" for n in range(6)}
                series = [s for s in series if s["metric"]["label"] == "Core 3"]
            assert len(series) == 1
            points = {ts: float(value) for ts, value in series[0]["values"]}
            assert len(points) == window // step + 1
            return points

        boundary = math.ceil(PEAK / step) * step
        for pid in (28, 29, 31):
            assert max(curve("antes", pid).values()) == 68
            points = curve("pico", pid)
            assert max(points.values()) == points[boundary] == 85
        for pid in (28, 33, 31):
            points = curve("media", pid)
            assert math.isclose(points[boundary], 68 + 17 * STEP / step)
        assert float(results[window, "periodo"][0]["value"][1]) == 85
        print(f"{window // 3600} h, paso {step} s · puntual 68 °C, pico 85 °C, "
              f"media del intervalo {points[boundary]:.4f} °C, máximo del periodo 85 °C")


def memory(batch):
    for name in ("invitado", "hosts", "debian", "contenedor"):
        panels = catalog(name)
        for p in panels.values():
            for t in p.get("targets", []):
                if "memory_" in t["expr"]:
                    assert "1024^3" not in t["expr"]
        if name == "invitado":
            global_cpu = panels[14]
            assert global_cpu["gridPos"]["y"] > panels[21]["gridPos"]["y"]
            fields = global_cpu["fieldConfig"]["defaults"]
            assert fields["min"] == 0 and fields["max"] == 100 and fields["decimals"] >= 3
            assert "var-invitado=" in fields["links"][0]["url"]
            for key in ("proxy", "big"):
                batch["cpu", key] = dict(query=resolver(target(panels, 14), 3600, "vm", key), time=END)
            for pid in (5, 6, 10):
                assert panels[pid]["fieldConfig"]["defaults"]["unit"] == "bytes"
            for key in RAM:
                for pid, ref in ((5, "A"), (6, "A"), (10, "A"), (10, "B")):
                    expr = resolver(target(panels, pid, ref), 3600, "vm", key)
                    batch[key, pid, ref] = dict(query=expr, time=END)
        if name == "hosts":
            table = panels[5]
            columns = table["transformations"][-1]["options"]["renameByName"]
            units = {
                override["matcher"]["options"]: field["value"]
                for override in table["fieldConfig"]["overrides"]
                for field in override["properties"] if field["id"] == "unit"
            }
            for ref in ("C", "D"):
                assert units[columns[f"Value #{ref}"]] == "bytes"
                batch["tabla", ref] = dict(query=resolver(target(panels, 5, ref), 3600, "vm"), time=END)
        for pid in {"hosts": [7], "debian": [7, 8], "contenedor": [2, 3, 5, 6]}.get(name, []):
            assert panels[pid]["fieldConfig"]["defaults"]["unit"] == "bytes"
            expr = resolver(target(panels, pid), 3600, "vm", invitado="proxy")
            batch[name, pid] = dict(query=expr, time=END)


def check_memory(results):
    for key in ("proxy", "big"):
        cpu = results["cpu", key]
        assert [s["metric"]["name"] for s in cpu] == list(reversed(GUESTS))
        for index, series in enumerate(reversed(cpu), start=1):
            assert math.isclose(float(series["value"][1]), index / 1000)
    for index, ref in enumerate(("C", "D")):
        table = {s["metric"]["name"]: float(s["value"][1]) for s in results["tabla", ref]}
        assert table == {name: v[index] for name, v in RAM.items() if v[index] is not None}
    for key, (used, size) in RAM.items():
        for pid, ref, expected in ((5, "A", used), (6, "A", size), (10, "A", used), (10, "B", size)):
            got = [float(s["value"][1]) for s in results[key, pid, ref]]
            assert got == ([] if expected is None else [expected]), (key, pid, got)
    for key, data in results.items():
        if key[0] in ("hosts", "debian", "contenedor"):
            assert [float(s["value"][1]) for s in data] == [RAM["proxy"][0]], key
    print("RAM en bytes · 44,4 MiB de 512 MiB, 13 GiB de 24 GiB, cero, ausencia y Debian correctos")
    print("CPU de los invitados · 12 series ordenadas idénticas con dos selecciones, sin plantillas")


def main():
    if not __debug__:
        raise SystemExit("Ejecuta sin -O para habilitar las aserciones")
    batch = {}
    temperatures(batch)
    memory(batch)
    with tempfile.TemporaryDirectory() as temp:
        file = Path(temp) / "paneles.om"
        with file.open("w") as stream:
            samples(stream)
        results = dict(zip(batch, evaluate(file, list(batch.values())), strict=True))
    check_temperatures(results)
    check_memory(results)
    print(f"{len(batch)} consultas PromQL correctas en el laboratorio")


if __name__ == "__main__":
    main()
