#!/usr/bin/env python3
"""Regresión de Intel RAPL con el motor PromQL real y contadores sintéticos."""
import argparse
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from urllib.parse import urlencode

STACK = Path(__file__).resolve().parents[1]
DASHBOARD = Path("grafana/dashboards/energia.json")
REVISION = "11138916cc05837058124a93817ec21bd6bce5bc"
SHA256 = "0c205ec8585379e57df3cd7236c3111a335a2c2df9e1197e80bc33124e6e253c"
DAY = 86400
WEEK = 7 * DAY
STEP = 15


def load_baseline(path):
    if path:
        raw = path.read_bytes()
    else:
        raw = subprocess.check_output(
            ["git", "show", f"{REVISION}:stacks/observabilidad/{DASHBOARD}"], cwd=STACK
        )
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("El JSON de referencia no coincide con la versión auditada")
    return json.loads(raw)


def panels(dashboard):
    for panel in dashboard["panels"]:
        yield panel
        if panel.get("panels"):
            yield from panels(panel)


def queries(before, after):
    """También comprueba los ajustes de Grafana que condicionan el cálculo."""
    for key in ("uid", "timezone"):
        if before[key] != after[key]:
            raise ValueError(f"Cambio en {key}")
    variables = {var["name"]: var for var in after["templating"]["list"]}
    for var in before["templating"]["list"]:
        for key in ("type", "query", "current"):
            if var[key] != variables[var["name"]][key]:
                raise ValueError(f'Cambio en {var["name"]}.{key}')

    updated = {p["id"]: p for p in panels(after)}
    pairs = {}
    for panel in panels(before):
        if not panel.get("targets"):
            continue
        pid = panel["id"]
        new = updated[pid]
        for key in ("datasource", "interval", "timeFrom", "maxDataPoints"):
            if panel.get(key) != new.get(key):
                raise ValueError(f"Cambio en panel {pid}, {key}")
        if panel["fieldConfig"]["defaults"]["unit"] != new["fieldConfig"]["defaults"]["unit"]:
            raise ValueError(f"Cambio de unidad en panel {pid}")
        targets = {t["refId"]: t for t in new["targets"]}
        for target in panel["targets"]:
            ref = target["refId"]
            for key in ("interval", "range", "instant"):
                if target.get(key) != targets[ref].get(key):
                    raise ValueError(f"Cambio en {pid}{ref}, {key}")
            pairs[f"{pid}{ref}"] = target["expr"], targets[ref]["expr"]
    return pairs


@dataclass
class Fixture:
    """Muestras cada 15 s, con 8 W de paquete y 2 W de DRAM por defecto."""

    name: str
    seconds: int
    queries: list = field(default_factory=list)
    sensors: dict = field(default_factory=dict)

    def __post_init__(self):
        intervals = range(self.seconds // STEP + 1)
        self.package = {i: i * 120 for i in intervals}
        self.dram = {i: i * 30 for i in intervals}

    def write(self, stream, start):
        for domain, data, path in (("package", self.package, "0"), ("dram", self.dram, "0:1")):
            metric = f'node_rapl_{domain}_joules_total'
            labels = f'job="node",host="proxmox",path="/test/intel-rapl:{path}"'
            for i, value in data.items():
                print(f"{metric}{{{labels}}} {value} {start + i * STEP}", file=stream)
        for metric, samples in self.sensors.items():
            for offset, value in samples.items():
                print(f"{metric} {value} {start + offset}", file=stream)


def check(case, pairs, end, expected, *, window=None, price=0.20, margin=10, interval="1m"):
    """Cada expresión se contrasta con un valor físico y con su homóloga."""
    seconds = window or end
    replacements = {
        "$__range_s": str(seconds), "$__range": f"{seconds}s",
        "$__interval": interval, "${tarifa:raw}": str(price), "${margen:raw}": str(margin),
    }

    def expand(expr):
        if expr is None:
            return None
        for key, value in replacements.items():
            expr = expr.replace(key, value)
        return expr

    for key, value in expected.items():
        old, new = map(expand, pairs[key])
        case.queries.append((end, key, old, new, value))


def totals(kwh, price=0.20, margin=10, *, watts=10):
    factor = 1 + margin / 100
    return {
        "2A": watts, "3A": kwh, "4A": kwh * price,
        "8A": watts * factor, "9A": kwh * factor, "10A": kwh * price * factor,
    }


def scenarios(pairs, added):
    end = 2 * WEEK
    normal = Fixture("14 días completos", end)
    for window in (900, 3600, 21600, DAY, WEEK, end):
        for price, margin in ((0.20, 10), (0.1575, 0), (0.32, 25)):
            # Referencia de 10 W durante el periodo, en horas.
            kwh = 0.010 * (window / 3600)
            annual = 0.010 * 8760 * price
            expected = {
                **totals(kwh, price, margin),
                "1A": 10, "5A": 8, "5B": 2, "6A": 0.192, "6B": 0.048,
                "7A": annual, "11A": annual * (1 + margin / 100), "13A": 10,
            }
            if expected.keys() != pairs.keys():
                raise ValueError("Cobertura incompleta de consultas RAPL")
            check(normal, pairs, end, expected, window=window, price=price, margin=margin)
    check(normal, added, end, {"14A": 100})
    yield normal

    # La última hora sube de 10 a 20 W. La proyección debe usar la semana entera.
    rising = Fixture("Última hora con el doble de potencia", WEEK)
    last_hour = (WEEK - 3600) // STEP
    for i in range(last_hour + 1, WEEK // STEP + 1):
        rising.package[i] += (i - last_hour) * 150
    # El contador arranca en cero y rate limita la extrapolación en ese punto.
    weekly_mean = 10 + 36000 / WEEK
    check(rising, pairs, WEEK, {
        **totals(0.020, watts=20), "1A": 20, "5A": 18, "5B": 2,
        "7A": weekly_mean * 8.76 * 0.20, "11A": weekly_mean * 8.76 * 0.20 * 1.10,
    }, window=3600)
    yield rising

    # El límite izquierdo queda fuera del vector. Solo se cuentan los tiempos 15..900.
    for missing in (3, 4):
        # El hueco solo afecta a la DRAM en la parte central del periodo.
        gap = Fixture(f"15 min, {60 - missing}/60 muestras", 900)
        for i in range(21, 21 + missing):
            del gap.dram[i]
        expected = totals(0.0025)
        if missing > 3:
            expected = dict.fromkeys(expected)
        check(gap, pairs, 900, {"1A": 10, **expected, "7A": None, "11A": None})
        check(gap, added, 900, {"14A": 100 * (60 - missing) / 60})
        yield gap

    # Los datos empiezan a los 15 s. Hay 40 320 muestras, falta la prueba de antigüedad.
    short = Fixture("Semana sin muestra de anclaje", WEEK)
    del short.dram[0]
    check(short, pairs, WEEK, {**totals(1.68), "7A": None, "11A": None})
    yield short

    for missing in (2016, 2017):
        week = Fixture(f"Semana, {40320 - missing}/40320 muestras", WEEK)
        for i in range(101, 101 + missing):
            del week.package[i]
        annual = {"7A": 17.52, "11A": 19.272}
        check(week, pairs, WEEK, annual if missing == 2016 else dict.fromkeys(annual))
        yield week

    reset = Fixture("Reinicio del paquete en mitad del periodo", 900)
    for i in range(30, 61):
        reset.package[i] -= 29 * 120
    check(reset, pairs, 900, {**totals(0.0025), "1A": 10, "13A": 10})
    yield reset

    # Una vuelta de rango sí pierde los 120 J hasta el máximo entre t=585 y 600.
    wrap = Fixture("Vuelta de un contador de 4800 J", 900)
    for i in wrap.package:
        wrap.package[i] %= 4800
    watts = 10 - 120 / (900 - STEP)
    check(wrap, pairs, 900, totals(watts * 900 / 3600000, watts=watts))
    yield wrap

    # En t=870 s el paquete añade 1350 J en 15 s (90 W). Luego baja a 8 W.
    peak = Fixture("Pico de 92 W entre puntos", 900)
    for i in range(58, 61):
        peak.package[i] += 1350 - 120
    check(peak, pairs, 870, {"1A": 92, "13A": 92}, interval="15s")
    check(peak, pairs, 900, {"1A": 10, "13A": 10}, interval="15s")
    check(peak, pairs, 900, {"1A": 10, "13A": 92}, interval="5m")
    yield peak

    cold = Fixture("Solo una muestra", 0)
    check(cold, pairs, 0, dict.fromkeys(pairs), window=STEP)
    yield cold

    outage = Fixture("Ambos contadores interrumpidos dos minutos", 780)
    check(outage, pairs, 900, {"1A": None, **dict.fromkeys(totals(0))})
    yield outage

    absent = Fixture("Falta toda la DRAM", DAY)
    absent.dram.clear()
    # El gráfico diario original conserva el componente disponible.
    check(absent, pairs, DAY, {
        **dict.fromkeys(totals(0)), "1A": None, "5A": 8, "5B": None,
        "6A": 0.192, "6B": None, "7A": None, "11A": None, "13A": None,
    })
    check(absent, added, DAY, {"14A": None})
    yield absent


def thermal(added):
    sensors = Fixture("Límites térmicos dinámicos", 600)
    # Límites sintéticos distintos de los del host. A los 600 s falta el crítico.
    for chip, high, critical in (("platform_coretemp_0", 87, 94), ("nvme_nvme0", 68, 75)):
        labels = f'{{job="node",host="proxmox",chip="{chip}",sensor="temp1"}}'
        sensors.sensors["node_hwmon_temp_celsius" + labels] = {
            15: high - 1, 30: high, 45: critical, 600: high
        }
        sensors.sensors["node_hwmon_temp_max_celsius" + labels] = {15: high, 600: high}
        sensors.sensors["node_hwmon_temp_crit_celsius" + labels] = {15: critical}
    for end, state in ((15, 0), (30, 1), (45, 2), (600, None)):
        check(sensors, added, end, {"21A": state, "23A": state})
    check(sensors, added, 45, {"24A": 86, "25A": 89, "26A": 94})
    return sensors


# El límite de muestras de promtool test rules impide evaluar ventanas largas.
# Se usa un servidor aislado sin scrapes, con TSDB temporal y sin puertos publicados.
LAB = """
promtool tsdb create-blocks-from openmetrics --max-block-duration=28d -q /tmp/rapl.om /prometheus
prometheus --config.file=/tmp/rapl.yml --storage.tsdb.path=/prometheus \
  --web.listen-address=127.0.0.1:9090 --log.level=error >&2 &
pid=$!
trap 'kill "$pid" || true; wait "$pid" || true' EXIT
attempts=0
until wget -T 2 -qO /dev/null http://127.0.0.1:9090/-/ready 2>/dev/null; do
  kill -0 "$pid"
  attempts=$((attempts+1))
  test "$attempts" -lt 300
  sleep 0.1
done
while read -r endpoint body; do
  wget -T 30 -qO- --post-data="$body" "http://127.0.0.1:9090/api/v1/$endpoint"
  echo
done
"""


def run_lab(cases, temp):
    data = temp / "rapl.om"
    requests = []
    with data.open("w") as stream:
        start = 1704067200  # 2024-01-01 UTC
        for case in cases:
            case.write(stream, start)
            for end, _, old, new, _ in case.queries:
                for expr in (old, new):
                    if expr is not None:
                        requests.append({"time": start + end, "query": expr})
            # Separación mayor que la semana consultada más la ventana de anclaje.
            start += case.seconds + 8 * DAY
        print("# EOF", file=stream)
    for vector in evaluate(data, requests):
        if len(vector) > 1:
            raise AssertionError(f"Se esperaba una única serie o ausencia, llegó {vector}")
        yield float(vector[0]["value"][1]) if vector else None


def evaluate(data, requests):
    """Ejecuta un lote de consultas exactas y de rango en la misma TSDB desechable."""
    compose = (STACK / "compose.yaml").read_text().splitlines()
    image, = [line.split()[1] for line in compose if line.strip().startswith("image: prom/prometheus:")]
    config = data.parent / "rapl.yml"
    config.write_text("storage:\n  tsdb:\n    retention:\n      time: 365d\n")
    batch = []
    for params in requests:
        endpoint = "query_range" if "start" in params else "query"
        batch.append(f"{endpoint} {urlencode(params)}")
    config.chmod(0o644)
    data.chmod(0o644)
    cmd = [
        "docker", "run", "--pull=never", "--rm", "-i", "--network=none",
        "--volume", "/prometheus",
        "-v", f"{data}:/tmp/rapl.om:ro", "-v", f"{config}:/tmp/rapl.yml:ro",
        "--entrypoint", "/bin/sh", image, "-ec", LAB,
    ]
    result = subprocess.run(
        cmd, input="\n".join(batch) + "\n", text=True, stdout=subprocess.PIPE, check=True
    )
    lines = result.stdout.splitlines()
    if len(lines) != len(requests):
        raise AssertionError(f"Se esperaban {len(requests)} respuestas y llegaron {len(lines)}")
    for line, params in zip(lines, requests):
        answer = json.loads(line)
        kind = "matrix" if "start" in params else "vector"
        if answer.get("warnings") or answer["data"]["resultType"] != kind:
            raise AssertionError(answer)
        yield answer["data"]["result"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="JSON de referencia si falta el historial Git")
    args = parser.parse_args()
    dashboard = json.loads((STACK / DASHBOARD).read_text())
    pairs = queries(load_baseline(args.baseline), dashboard)
    added = {
        f'{p["id"]}A': (None, p["targets"][0]["expr"])
        for p in panels(dashboard) if p["id"] in (14, 21, 23, 24, 25, 26)
    }
    cases = list(scenarios(pairs, added))
    cases.append(thermal(added))
    count = missing = extra = 0
    with tempfile.TemporaryDirectory() as temp:
        results = run_lab(cases, Path(temp))
        for case in cases:
            for end, key, original, _, expected in case.queries:
                old = next(results) if original else None
                new = next(results)
                ok = new is None if expected is None else new is not None and abs(new - expected) < 1e-10
                if (original and old != new) or not ok:
                    raise AssertionError(
                        f"{case.name} t={end}s {key}: referencia={expected}, antes={old}, después={new}"
                    )
                if original:
                    count += 1
                    missing += expected is None
                else:
                    extra += 1
            print(f"{case.name} · {len(case.queries)} verificaciones")
    print(f"{len(pairs)} consultas, {len(cases) - 1} escenarios de regresión, "
          f"{count - missing} pares con diferencia nula y {missing} ausencias coincidentes")
    print(f"{extra} comprobaciones adicionales de cobertura y temperatura")


if __name__ == "__main__":
    main()
