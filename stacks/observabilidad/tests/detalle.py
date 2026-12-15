"""Contrasta cada réplica de 04c con las series de un laboratorio local."""

import json
import math
import os
import re
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener

base = os.environ["URL"]
if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]+", base):
    raise ValueError("Solo se admite el laboratorio")
fin = int(os.environ["FIN"])
api = build_opener(ProxyHandler({}))


def get(path):
    with api.open(base + path, timeout=20) as r:
        return json.load(r)


def consulta(expr, t=fin):
    params = urlencode({"query": expr, "time": t})
    respuesta = get("/api/datasources/proxy/uid/homelab-prometheus/api/v1/query?" + params)
    assert respuesta["status"] == "success" and not respuesta.get("warnings")
    return respuesta["data"]["result"]


def uno(filas):
    assert len(filas) <= 1
    return float(filas[0]["value"][1]) if filas else None


d = get("/api/dashboards/uid/homelab-contenedor")["dashboard"]
servidor, selector = d["templating"]["list"]
origen = consulta('up{job="cadvisor"}')[0]["metric"]["instance"]
paneles = {p["id"]: p for p in d["panels"]}


def resolver(expr, clave):
    return (
        expr.replace("${servidor}", origen)
        .replace("${contenedor}", clave)
        .replace("$__range", "1h")
        .replace("$__rate_interval", "1m")
    )


def valor(i, clave, j=0, t=fin):
    expr = resolver(paneles[i]["targets"][j]["expr"], clave)
    return uno(consulta(expr, t))


opciones = resolver(selector["query"], "").removeprefix("query_result(").removesuffix(")")
nombres = {r["metric"]["name"] for r in consulta(opciones)}
activas = detenidas = 0
for r in consulta("homelab_docker_state"):
    m = r["metric"]
    clave = "/".join(m[k] for k in ("motor", "proyecto", "servicio"))
    etiquetas = "{" + ",".join(f'{k}="{m[k]}"' for k in ("motor", "proyecto", "servicio")) + "}"
    assert clave in nombres
    estado = float(r["value"][1])
    ok = uno(consulta('homelab_docker_success{motor="' + m["motor"] + '"}'))
    assert valor(7, clave) is None and valor(7, clave, 1) == ok
    assert valor(8, clave) == (estado if ok else None) and valor(8, clave, 1) is None
    ram = "homelab_docker_memory_bytes" + etiquetas
    cpu = "homelab_docker_cpu_seconds_total" + etiquetas
    if estado == 1 and ok and uno(consulta("homelab_docker_stats_success" + etiquetas)):
        activas += 1
        assert valor(2, clave) == valor(5, clave) == valor(6, clave) == uno(consulta(ram))
        assert valor(1, clave) == valor(4, clave) == uno(consulta(f"rate({cpu}[5m])"))
    else:
        detenidas += 1
        assert valor(1, clave) is None and valor(2, clave) is None
    assert valor(3, clave) == uno(consulta(f"max_over_time({ram}[1h])"))
    if ok:
        assert valor(6, clave, 1) == uno(consulta(ram, fin - 3600))
    for i, j in [(1, 0), (2, 0), (7, 0), (7, 1), (8, 0)]:
        assert valor(i, clave, j, fin + 180) is None

visibles = 0
for r in consulta('sum by(name) (container_memory_working_set_bytes{job="cadvisor",name!=""})'):
    nombre = r["metric"]["name"]
    assert nombre in nombres and "/" not in nombre
    assert valor(8, nombre) is None and valor(8, nombre, 1) == 7
    assert valor(7, nombre, 1) is None and valor(7, nombre) == 1
    assert valor(2, nombre) == float(r["value"][1])
    cpu = 'container_cpu_usage_seconds_total{job="cadvisor",name="' + nombre + '"}'
    assert math.isclose(valor(1, nombre), uno(consulta(f"sum(rate({cpu}[1m]))")))
    visibles += 1
for i in [1, 2, 3, 4, 5, 6, 7, 8]:
    for j in range(len(paneles[i]["targets"])):
        assert valor(i, "ausente/prueba/ejemplo", j) is None
assert activas
print(f"04c · {activas} réplicas con uso, {detenidas} sin uso actual, {visibles} visibles en cAdvisor")
