"""Consulta los paneles de 06b en el laboratorio de Grafana y Prometheus."""

import json
import os
from urllib.parse import urlencode
from urllib.request import urlopen

url = os.environ["URL"]
assert url.startswith("http://127.0.0.1:")
fin = int(os.environ["FIN"])
fallo = os.getenv("ESCENARIO") == "caida"


def get(path):
    with urlopen(url + "/api/" + path, timeout=6) as r:
        return json.load(r)


red = get("dashboards/uid/homelab-red")["dashboard"]
assert sum("homelab-dns/" in l.get("url", "") for l in red["links"]) == 1
vista = get("dashboards/uid/homelab-dns")["dashboard"]
total = 0
for p in vista["panels"]:
    for target in p.get("targets", []):
        for t, valido in [(fin, not fallo), (fin - 960, False), (fin - 1800, True)]:
            args = urlencode({"query": target["expr"], "time": t})
            filas = get(
                "datasources/proxy/uid/homelab-prometheus/api/v1/query?" + args
            )["data"]["result"]
            if p["id"] in (1, 12):
                assert [float(f["value"][1]) for f in filas] == [int(valido)], p["id"]
            else:
                assert len(filas) == int(valido), p["id"]
            total += 1
print(total, "consultas DNS correctas")
