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
servidor, *proyectos, selector = d["templating"]["list"]
origen = consulta('up{job="cadvisor"}')[0]["metric"]["instance"]
paneles = {p["id"]: p for p in d["panels"]}


def resolver(expr, clave):
    return (
        expr.replace("${servidor}", origen)
        .replace("${proyecto}", clave.split("/")[1] if "/" in clave else "")
        .replace("${contenedor}", clave)
        .replace("$__range", "1h")
        .replace("$__rate_interval", "1m")
    )


def valor(i, clave, j=0, t=fin):
    expr = resolver(paneles[i]["targets"][j]["expr"], clave)
    return uno(consulta(expr, t))


nombres = set()
for proyecto in proyectos[0]["query"].split(",") if proyectos else [""]:
    opciones = resolver(selector["query"], f"_/{proyecto}/_").removeprefix("query_result(").removesuffix(")")
    opciones = {r["metric"]["name"] for r in consulta(opciones)}
    if proyectos:
        assert opciones and all(x.split("/")[1] == proyecto for x in opciones)
    nombres.update(opciones)
activas = detenidas = 0
for r in consulta("homelab_docker_state"):
    m = r["metric"]
    clave = "/".join(m[k] for k in ("motor", "proyecto", "servicio"))
    etiquetas = "{" + ",".join(f'{k}="{m[k]}"' for k in ("motor", "proyecto", "servicio")) + "}"
    if proyectos and m["proyecto"] not in proyectos[0]["query"].split(","):
        assert float(r["value"][1]) == 0 and clave not in nombres
        continue
    assert clave in nombres
    if proyectos:
        for i in [201, 202, 203, 204, 205, 206]:
            for target in paneles[i]["targets"]:
                filas = consulta(resolver(target["expr"], clave))
                assert len(filas) <= 1 and all(f["metric"]["name"] == clave for f in filas)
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
    assert (proyectos or nombre in nombres) and "/" not in nombre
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


def comprobar_centro():
    def vista(uid):
        d = get("/api/dashboards/uid/homelab-" + uid)["dashboard"]
        return d["templating"]["list"], {p["id"]: p for p in d["panels"]}

    filtros, docker = vista("docker")
    lista, compose = vista("motores")
    assert [v["name"] for v in filtros] == ["motor", "proyecto", "servicio"]
    assert [v["name"] for v in lista] == ["proyecto"] and lista == proyectos
    assert all("cAdvisor" not in p["title"] for p in docker.values())
    grupos = lista[0]["query"].split(",")
    motores = filtros[0]["query"].replace(",", "|")

    def filas(panel, grupo, indice=0, t=fin):
        expr = panel["targets"][indice]["expr"]
        expr = expr.replace("${proyecto}", grupo).replace("${motor:regex}", motores)
        expr = expr.replace("${proyecto:regex}", grupo).replace("${servicio:regex}", ".*")
        return consulta(expr, t)

    for i, campo in enumerate(["containers", "running", "exited", "unhealthy", "unchecked", "unmapped"]):
        ficha = docker[150 + i]
        if os.environ.get("ESCENARIO") == "caida":
            assert not filas(ficha, "")
        else:
            assert uno(filas(ficha, "")) == uno(consulta(f"sum(homelab_docker_{campo})"))
        assert not filas(ficha, "", t=fin + 180)

    if os.environ.get("ESCENARIO") == "caida":
        for i in [140, 141]:
            assert not filas(docker[i], "|".join(grupos))
        assert filas(docker[131], "|".join(grupos))
        print("04 · con un lector caído se conservan las curvas válidas y se ocultan los totales")
        return

    for vista_actual, grupo in [(compose, grupo) for grupo in grupos] + [(docker, "|".join(grupos))]:
        estados = consulta('homelab_docker_state{proyecto=~"' + grupo + '"}')
        claves = {"/".join(r["metric"][k] for k in ("motor", "proyecto", "servicio")) for r in estados}
        for j in (0, 1, 4, 5):
            assert {r["metric"]["clave"] for r in filas(vista_actual[120], grupo, j)} == claves
        for i in range(130, 136):
            series = filas(vista_actual[i], grupo)
            etiquetas = {"/".join(r["metric"][k] for k in ("motor", "proyecto", "servicio")) for r in series}
            assert etiquetas <= claves and len(etiquetas) == len(series)
            if i < 132:
                activos = sum(float(r["value"][1]) == 1 for r in estados)
                assert len(series) == activos
                assert math.isclose(
                    uno(filas(vista_actual[i + 10], grupo)), sum(float(r["value"][1]) for r in series)
                )
            assert not filas(vista_actual[i], grupo, t=fin + 180)
    print(f"04 y 04b · {len(grupos)} proyectos, inventario, totales y seis gráficas contrastados")


if proyectos and os.environ.get("ESCENARIO", "normal") in ("normal", "caida"):
    comprobar_centro()
