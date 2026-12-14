"""Verifica en Grafana las consultas del Resumen ampliado y Disponibilidad.

Desde stacks/observabilidad en un laboratorio aislado con Playwright disponible
en NODE_PATH y CHROME apuntando a Chromium si no se usa el navegador incluido.

KUMA=1 tests/laboratorio.sh bash -ec 'python3 -B tests/kuma_panel.py && node tests/kuma.cjs'
"""
import json
import os
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler


def comprobar():
    fin = int(os.environ["FIN"])
    url = os.environ["URL"]
    assert url.startswith("http://127.0.0.1:")
    client = build_opener(ProxyHandler({}))

    def obtener(path):
        with client.open(url + path, timeout=15) as result:
            return json.load(result)

    def consultar(dashboard, pid, final=fin, rango=21600, selector=".*", serie=False):
        panel = next(p for p in dashboard["panels"] if p["id"] == pid)
        expr = panel["targets"][0]["expr"].replace("${servicio:regex}", selector)
        params = dict(query=expr.replace("$__range", str(rango) + "s"))
        params.update(dict(start=final-rango, end=final, step=60) if serie else dict(time=final))
        path = "query_range" if serie else "query"
        data = obtener("/api/datasources/proxy/uid/homelab-prometheus/api/v1/" + path + "?" + urlencode(params))
        assert data["status"] == "success"
        rows = data["data"]["result"]
        values = {row["metric"].get("servicio", "-"):
                  [float(v) for _, v in (row["values"] if serie else [row["value"]])] for row in rows}
        assert len(values) == len(rows), f"Series duplicadas en panel {pid}"
        return values

    for key, offset in [("resumen", 100), ("kuma", 0)]:
        dashboard = obtener("/api/dashboards/uid/homelab-" + key)["dashboard"]
        timeline = consultar(dashboard, 5+offset, serie=True)
        assert len(timeline) == 18
        assert all(len(s) == 361 for s in timeline.values())
        assert all(row[-201] == 4 for row in timeline.values())
        assert timeline["Correo"][-1] == 4
        assert timeline["Caddy"][-1] == 2
        assert timeline["Calendario"][-1] == 3
        assert timeline["Immich"][-141] == 0
        assert timeline["Jellyfin"][-1] == 1
        # La única lectura válida coincide con el extremo inicial, que queda
        # fuera de los selectores de rango de Prometheus. Mantener cada fila.
        corte = consultar(dashboard, 5+offset, fin-195*60, 26*60, serie=True)
        assert len(corte) == 18 and all(row == [1.] + [4.] * 26 for row in corte.values())
        assert consultar(dashboard, 5+offset, fin+7200, 3600, serie=True) == {"Sondas": [4.] * 61}
        for pid, val in [(1, 1), (2, 15), (3, 0), (4, 1), (9, 1), (10, 1), (12, 0), (13, 12)]:
            assert consultar(dashboard, pid+offset) == {"-": [val]}, pid
            assert consultar(dashboard, pid+offset, fin-195*60, 900) == ({"-": [0]} if pid == 1 else {})
            assert consultar(dashboard, pid+offset, fin+7200, 3600) == {}
        print(dashboard["uid"], "· cinco estados, fallo de recogida y ausencia de datos verificados")

    for selector, n in [("Jellyfin", 1), ("Jellyfin|Immich", 2), ("SQL Server", 1)]:
        assert consultar(dashboard, 2, selector=selector) == {"-": [n]}
        assert len(consultar(dashboard, 5, selector=selector, serie=True)) == n
    print("Selecciones de servicio verificadas")


if __name__ == "__main__":
    comprobar()
