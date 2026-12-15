"""Verifica en Grafana de laboratorio la pérdida de firmas, del scrape y del destino."""

import json
import os
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener

url = os.environ["URL"]
assert url.startswith("http://127.0.0.1:") and os.environ["ESCENARIO"] == "caida"
api = build_opener(ProxyHandler({}))


def get(path):
    with api.open(url + path, timeout=10) as response:
        return json.load(response)


panels = {p["id"]: p for p in get("/api/dashboards/uid/homelab-sql")["dashboard"]["panels"]}
assert get("/api/dashboards/uid/homelab-motores")["dashboard"]["uid"] == "homelab-motores"
cases = [(80, 14), (65, None), (50, 14), (35, 9), (20, 0), (5, -1)]
if os.getenv("SQL_LOCAL") == "1":
    cases.append((90, -1))  # Datos presentes pero caducados.
for minutes, state in cases:
    for pid in (1, 7, 3, 11, 15, 16):
        for target in panels[pid]["targets"]:
            params = urlencode({"query": target["expr"], "time": int(os.environ["FIN"]) - minutes * 60})
            result = get("/api/datasources/proxy/uid/homelab-prometheus/api/v1/query?" + params)["data"][
                "result"
            ]
            values = [float(r["value"][1]) for r in result]
            if pid in (1, 7):
                assert values == ([] if state is None else [state]), (minutes, pid, values)
            else:
                expected = state == 14 or (state == 9 and pid != 3)
                assert len(values) == int(expected), (minutes, pid, values)
print("SQL · fuente ausente, recuperación, lectura parcial, vacía y fallida verificadas")
