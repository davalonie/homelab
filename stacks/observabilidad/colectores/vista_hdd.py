"""Añade la sección HDD a 07 y genera 07c a partir de las vistas instaladas."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

STACK = Path(__file__).resolve().parents[1]
SELECT = '{job="node",host="debian"}'
MATCH = "on(job,instance)"
HDD = "homelab-hdd"


def metric(field):
    return "homelab_hdd_" + field + SELECT


def fresh(kind):
    limit = 180 if kind == "fs" else 1300
    age = f'(time() - {metric(kind + "_timestamp_seconds")})'
    return f'(({age} >= 0) and ({age} < {limit}) and {MATCH} (up{SELECT} == 1))'


def value(field, kind="smart"):
    return (f'({metric(field)} and {MATCH} {fresh(kind)} '
            f'and {MATCH} ({metric(kind + "_success")} == 1))')


def disk_rate(name):
    return (f'(rate(node_disk_{name}_total{SELECT}[$__rate_interval]) '
            f'and on(job,instance,device) {value("device_info", "fs")})')


def link(title, uid):
    return dict(type="link", title=title, url=f"/d/{uid}/vista", keepTime=True,
                includeVars=False, targetBlank=False, icon="dashboard")


def build(storage, nvme):
    overview, health = deepcopy(storage), deepcopy(nvme)
    models = {p["id"]: p for p in nvme["panels"]}
    health.update(uid=HDD, title="07c · Salud HDD", templating={"list": []}, panels=[],
                  description="Disco USB de bibliotecas en Debian. SMART cada diez minutos cuando gira.")
    health["links"] = nvme["links"][:2] + [link("Almacenamiento", storage["uid"]),
                                            link("Salud NVMe", nvme["uid"])]
    overview["links"] = [l for l in overview["links"] if "/"+HDD+"/" not in l.get("url", "")]
    overview["links"].insert(2, link("Salud HDD", HDD))
    ids = set(range(701, 712))
    if any(p["id"] in ids for p in overview["panels"]):
        if not any(p["id"] == 701 and p["title"] == "HDD USB · bibliotecas" for p in overview["panels"]):
            raise ValueError("ID de panel ocupado")
        overview["panels"] = [p for p in overview["panels"] if p["id"] not in ids]
    y = max(p["gridPos"]["y"] + p["gridPos"]["h"] for p in overview["panels"])

    def add(view, pid, title, pos, series=(), unit="short", detail="", mapping=None, decimals=0):
        x, top, w, h = pos
        chart = h > 4
        panel = deepcopy(models[1 if not series else 6 if chart else 2])
        panel.update(id=pid, title=title, gridPos=dict(x=x, y=top, w=w, h=h), description=detail)
        view["panels"].append(panel)
        if not series:
            return
        defaults = panel["fieldConfig"]["defaults"]
        panel["fieldConfig"]["overrides"] = []
        defaults.update(unit=unit, decimals=decimals, mappings=[], noValue="Sin lectura")
        if mapping:
            defaults["mappings"] = [dict(type="value", options={
                str(k): dict(text=v[0], color=v[1], index=i) for i, (k, v) in enumerate(mapping.items())
            })]
        if not chart:
            defaults["color"] = dict(mode="fixed", fixedColor="blue")
            panel["options"]["text"]["valueSize"] = 26
        panel["targets"] = [dict(refId=chr(65+i), expr=e, legendFormat=label, instant=not chart, range=chart)
                            for i, (label, e) in enumerate(series)]

    def stat(view, pid, name, x, top, expr, **kwargs):
        add(view, pid, name, (6*x, top, 6, 4), [(name, expr)], **kwargs)

    ok = {0: ("Fallo", "red"), 1: ("Correcto", "green")}
    mount = {0: ("Ausente", "red"), 1: ("Lectura y escritura", "green"), 2: ("Solo lectura", "orange")}
    size, avail, used, state = [value(k, "fs") for k in ("size_bytes", "avail_bytes", "used_bytes", "mount_state")]
    add(overview, 701, "HDD USB · bibliotecas", (0, y, 24, 1))
    stat(overview, 702, "Montaje ext4", 0, y+1, state, mapping=mount,
         detail="Comprueba el disco, la partición y el punto de montaje de Debian.")
    stat(overview, 703, "Capacidad útil", 1, y+1, size, unit="bytes", decimals=2)
    stat(overview, 704, "Disponible", 2, y+1, avail, unit="bytes", decimals=2)
    stat(overview, 705, "Ocupación", 3, y+1, f"100 * {used} / ({size} > 0)", unit="percent", decimals=2)
    add(overview, 706, "HDD · espacio", (0, y+5, 12, 8), [("Usado", used), ("Disponible", avail)], "bytes", decimals=2)
    busy = "100 * " + disk_rate("io_time_seconds")
    add(overview, 707, "HDD · tiempo con E/S", (12, y+5, 12, 8), [("Ocupado", busy)], "percent",
        "Tiempo con operaciones de disco. Un valor cero también es posible con el motor girando.", decimals=1)
    for i, (name, suffixes, unit) in enumerate([
        ("Caudal", ("read_bytes", "written_bytes"), "Bps"),
        ("Operaciones", ("reads_completed", "writes_completed"), "iops"),
        ("Latencia por operación", ("read_time_seconds", "write_time_seconds"), "ms"),
    ]):
        data = []
        for j, suffix in enumerate(suffixes):
            expr = disk_rate(suffix)
            if i == 2:
                count = disk_rate(("reads_completed", "writes_completed")[j])
                expr = f"1000 * {expr} / ({count} > 0)"
            data.append((("Lectura", "Escritura")[j], expr))
        add(overview, 708+i, "HDD · "+name, (8*i, y+13, 8, 8), data, unit, decimals=2)
    # No extrapolar la carga inicial de una migración.
    history = metric("avail_bytes")
    forecast = (f'(-{avail} / (deriv({history}[7d]) < 0)) '
                f'and (count_over_time({history}[7d:1h]) >= 150) and ({state} == 1)')
    add(overview, 711, "HDD · tiempo hasta llenar el disco", (0, y+21, 24, 4),
        [("Tendencia", forecast)], "s", "Requiere al menos 150 horas con muestras en siete días y espacio decreciente.")
    overview["panels"][-1]["fieldConfig"]["defaults"]["noValue"] = "Sin tendencia suficiente"

    add(health, 1, "Disco USB · última comprobación", (0, 0, 24, 1))
    stat(health, 2, "Montaje ext4", 0, 1, state, mapping=mount)
    stat(health, 3, "Modo de energía", 1, 1, value("standby"),
         mapping={0: ("Activo o idle", "blue"), 1: ("En reposo", "green")},
         detail="Muestra puntual cada diez minutos. En reposo se omite la lectura de los atributos.")
    stat(health, 4, "Estado SMART", 2, 1, value("healthy"), mapping=ok,
         detail="Evaluación global cuando se consultó el disco. En reposo no se asume buena salud.")
    stat(health, 5, "Temperatura", 3, 1, value("temperature_celsius"), unit="celsius")
    add(health, 6, "Temperatura del HDD", (0, 5, 12, 8), [("SMART", value("temperature_celsius"))], "celsius")
    add(health, 7, "Reposo detectado", (12, 5, 12, 8), [("Reposo", value("standby"))],
        detail="1 indica standby o sleep. 0 indica activo o idle. Los huecos corresponden a muestras ausentes.")
    health["panels"][-1]["fieldConfig"]["defaults"]["custom"].update(lineInterpolation="stepAfter")
    add(health, 8, "Superficie y enlace USB", (0, 13, 24, 1))
    for i, (label, key) in enumerate([("Reasignados", "reallocated_sectors"), ("Pendientes", "pending_sectors"),
                                       ("Irrecuperables", "uncorrectable_sectors"), ("Errores CRC", "crc_errors")]):
        stat(health, 9+i, label, i, 14, value(key), mapping={0: ("0", "green")})
    add(health, 13, "Mecánica y uso", (0, 18, 24, 1))
    for i, (label, key) in enumerate([("Horas de encendido", "power_on_hours"), ("Arranques y paradas", "start_stop_count"),
                                       ("Ciclos de carga", "load_cycles"), ("Encendidos", "power_cycles")]):
        stat(health, 14+i, label, i, 19, value(key))
    add(health, 18, "Ciclos acumulados", (0, 23, 12, 8),
        [("Arranques y paradas", value("start_stop_count")), ("Carga de cabezales", value("load_cycles"))])
    add(health, 19, "Errores acumulados", (12, 23, 12, 8),
        [("Reasignados", value("reallocated_sectors")), ("CRC", value("crc_errors")), ("ext4", value("ext4_errors","fs"))])
    add(health, 20, "Diagnóstico · sin sondear los atributos en reposo", (0, 31, 24, 1))
    tests = {0: ("Correcto", "green"), 1: ("Cancelado", "orange"), 2: ("Interrumpido", "orange"),
             15: ("En curso", "blue"), **{i: ("Fallo", "red") for i in range(3, 9)}}
    stat(health, 21, "Último autotest", 0, 32, value("selftest_status"), mapping=tests)
    stat(health, 22, "Horas desde el test", 1, 32, value("selftest_age_hours"), detail="Horas de encendido transcurridas.")
    stat(health, 23, "Sondeo SMART", 2, 32, f'{metric("smart_success")} and {fresh("smart")}', mapping=ok,
         detail="Detectar reposo cuenta como un sondeo válido.")
    stat(health, 24, "Edad del sondeo", 3, 32, f'time() - {metric("smart_timestamp_seconds")}', unit="s")
    return overview, health


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("destino", type=Path)
    ap.add_argument("--discos", type=Path, default=STACK / "grafana/dashboards/discos.json")
    ap.add_argument("--nvme", type=Path, default=STACK / "opcionales/nvme.json")
    args = ap.parse_args()
    views = build(json.loads(args.discos.read_bytes()), json.loads(args.nvme.read_bytes()))
    for name, view in zip(("discos", "hdd"), views):
        with (args.destino / (name + ".json")).open("x") as f:
            json.dump(view, f, ensure_ascii=False, indent=2)
            f.write("\n")
