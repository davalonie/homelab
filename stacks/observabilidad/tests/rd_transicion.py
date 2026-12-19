"""Verifica los dos orígenes de 08 y el solapamiento de los contadores de errores."""

import json
import os
from urllib.parse import urlencode
from urllib.request import urlopen

url = os.environ["URL"]
assert url.startswith("http://127.0.0.1:")
fin = int(os.environ["FIN"])
corte = int(os.environ["RD_CORTE"])
fallo = os.getenv("ESCENARIO") == "caida"


def get(path):
    with urlopen(url + "/api/" + path, timeout=6) as r:
        return json.load(r)


vista = get("dashboards/uid/homelab-rustdesk")["dashboard"]
total = 0
for panel in vista["panels"]:
    for target in panel.get("targets", []):
        for t in (corte - 360, corte - 60, corte, corte + 60, fin - 600, fin):
            args = urlencode({"query": target["expr"], "time": t})
            rows = get("datasources/proxy/uid/homelab-prometheus/api/v1/query?" + args)[
                "data"
            ]["result"]
            valores = [float(r["value"][1]) for r in rows]
            if t == fin - 600:
                assert not valores
            elif fallo and t == fin:
                assert valores == ([0] if panel["id"] == 11 else [])
            else:
                assert len(valores) == 1, (panel["id"], t, valores)
                if panel["id"] == 4:
                    assert valores == [14 if t < corte else 17]
            total += 1
assert total == 78
print(total, "consultas de transición correctas")
