"""Evalúa las expresiones que Grafana ha provisionado en el laboratorio aislado."""

import json
import os
import re
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener

base = os.environ["URL"]
if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]+", base):
    raise ValueError("Se necesita el laboratorio local")
fin = int(os.environ["FIN"])
api = build_opener(ProxyHandler({}))


def get(path):
    with api.open(base + path, timeout=10) as r:
        return json.load(r)


def consulta(expr, t=fin):
    params = urlencode({"query": expr, "time": t})
    respuesta = get("/api/datasources/proxy/uid/homelab-prometheus/api/v1/query?" + params)
    assert respuesta["status"] == "success" and not respuesta.get("warnings")
    return respuesta["data"]["result"]


def vista(uid):
    return get("/api/dashboards/uid/homelab-" + uid)["dashboard"]


docker = vista("docker")
assert docker["title"] == "04 · Docker" and vista("debian")["title"] == "03b · VM Debian"
for nombre in ("invitado", "resumen", "motores", "contenedor", "red", "debian"):
    enlaces = [link for link in vista(nombre)["links"] if "/homelab-docker/" in link.get("url", "")]
    assert len(enlaces) == 1 and enlaces[0]["keepTime"], nombre
paneles = {p["id"]: p for p in docker["panels"]}
informe = paneles[112]["options"]["content"]
assert informe.count(" | Activo | ") == 13 and informe.count(" | Detenido | ") == 2


def datos(i, motor=".*", t=fin):
    expr = paneles[i]["targets"][0]["expr"].replace("${motor:regex}", motor)
    return consulta(expr, t)


fallo = os.environ.get("ESCENARIO") == "caida"
for i, n in zip(range(101, 105), [13, 2, 0, 0]):
    valores = datos(i)
    if fallo:
        assert not valores
    else:
        assert len(valores) == 1 and float(valores[0]["value"][1]) == n
    assert not datos(i, t=fin + 180)
    assert not datos(i, t=fin - 9 * 3600)
    # Un motor esperado desaparece sin dejar siquiera una serie de error.
    expr = paneles[i]["targets"][0]["expr"]
    assert not consulta(expr.replace("|identidad|", "|ausente|"))
    assert not consulta(expr.replace("time()", "(time()-60)"))
for i in [106, 107, 108, 109, 111]:
    for seleccion in ["datos", "datos|aplicaciones"]:
        resultado = datos(i, seleccion)
        assert {r["metric"]["motor"] for r in resultado} == set(seleccion.split("|"))
        assert not datos(i, seleccion, fin + 180)
    if i != 111:
        assert bool(datos(i, "identidad")) != fallo
if fallo:
    assert datos(111, "identidad")[0]["value"][1] == "0"
else:
    for t in (fin, fin - 15 * 60, fin - 3600, fin - 6 * 3600):
        for i in [108, 109]:
            assert len(datos(i, t=t)) == 5
print("Provisioning, enlaces, totales, selección, rankings y datos ausentes correctos")
