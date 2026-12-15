"""Contrasta tasas de red y disposición de 06 en Grafana local con CENTRO_DOCKER=1."""

import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener

url = os.environ["URL"]
assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]+", url)
fin = int(os.environ["FIN"])
api = build_opener(ProxyHandler({}))


def get(path):
    with api.open(url + path, timeout=15) as response:
        return json.load(response)


def consulta(expr):
    params = urlencode({"query": expr, "time": fin})
    resultado = get("/api/datasources/proxy/uid/homelab-prometheus/api/v1/query?" + params)
    assert resultado["status"] == "success" and not resultado.get("warnings")
    return {tuple(sorted(r["metric"].items())): float(r["value"][1]) for r in resultado["data"]["result"]}


def vista(uid):
    d = get("/api/dashboards/uid/homelab-" + uid)["dashboard"]
    return {p["id"]: p for p in d["panels"]}


def unidad(p):
    return p["fieldConfig"]["defaults"]["unit"]


red = vista("red")
assert red[9]["gridPos"]["w"] == 24 and red[9]["gridPos"]["x"] == 0
a, b = [red[i]["gridPos"] for i in [10, 11]]
assert a["y"] == b["y"] and a["w"] == b["w"] == 12 and a["x"] == 0 and b["x"] == 12
assert red[9]["gridPos"]["y"] >= a["y"] + a["h"]
assert all(unidad(red[i]) == "bytes" for i in [3, 4])
assert all(unidad(red[i]) == "ops" for i in [7, 8])
assert all(unidad(red[i]) == "bps" for i in [2, 5, 6, 10, 11])
invitados = consulta('pve_guest_info{job="pve",type=~"lxc|qemu",template!="1"}')
for i, direccion in [(10, "receive"), (11, "transmit")]:
    tasa = consulta(f'rate(pve_network_{direccion}_bytes_total{{job="pve"}}[5m])')
    esperados = {(dict(k)["instance"], dict(k)["id"]): 8 * n for k, n in tasa.items()}
    grafica = consulta(red[i]["targets"][0]["expr"])
    assert len(grafica) == len(invitados) > 0
    for campos, valor in grafica.items():
        labels = dict(campos)
        assert labels["name"] and valor == esperados[labels["instance"], labels["id"]]

for uid, trafico, disco in [
    ("hosts", [3], [18]),
    ("debian", [3], []),
    ("invitado", [11], [12]),
    ("docker", [132, 133], [134, 135]),
    ("motores", [132, 133], [134, 135]),
    ("contenedor", [205], [206]),
]:
    paneles = vista(uid)
    assert all(unidad(paneles[i]) == "Bps" for i in disco)
    for i in trafico:
        assert unidad(paneles[i]) == "bps"
        for target in paneles[i]["targets"]:
            expr = target["expr"]
            for var, valor in [
                ("$__rate_interval", "5m"),
                ("${invitado:regex}", ".+"),
                ("${motor:regex}", ".+"),
                ("${proyecto:regex}", ".+"),
                ("${servicio:regex}", ".+"),
                ("${proyecto}", "multimedia"),
                ("${contenedor}", "aplicaciones/multimedia/video"),
            ]:
                expr = expr.replace(var, valor)
            assert expr.count("8 * (") == 1
            tasas = consulta(expr)
            assert tasas and tasas == {k: v * 8 for k, v in consulta(expr.replace("8 * (", "(")).items()}

for nombre, ids in [("motores", [13]), ("servicios", [12, 13])]:
    ruta = Path(__file__).resolve().parents[1] / "opcionales" / (nombre + ".json")
    for p in json.loads(ruta.read_text())["panels"]:
        if p["id"] in ids:
            assert unidad(p) == "bps" and all(t["expr"].count("8 * (") == 1 for t in p["targets"])
print(f"Red en bits/s en siete vistas, disco en bytes/s y entrada y salida de {len(invitados)} invitados")
