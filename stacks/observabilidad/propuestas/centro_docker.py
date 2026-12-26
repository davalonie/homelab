"""Aplica las vistas global, por proyecto y por réplica a un lote privado de fase_docker."""

import argparse
import json
import re
from copy import deepcopy
from pathlib import Path

from fase_docker import BASE, RANGO, enlace, fila, vincular

PREFIJO = "homelab_docker_"
DS = {"type": "prometheus", "uid": "homelab-prometheus"}
COMPOSE = "/d/homelab-motores/vista?" + RANGO + "&var-proyecto="
DETALLE = "/d/homelab-contenedor/vista?" + RANGO + "&var-proyecto="
PROYECTO = "${__field.labels.proyecto}"
RUTA = "${__field.labels.motor}/${__field.labels.proyecto}/${__field.labels.servicio}"
LINKS = [
    {"title": "Ver contenedor", "url": DETALLE + PROYECTO + "&var-contenedor=" + RUTA},
    {"title": "Ver proyecto", "url": COMPOSE + PROYECTO},
]


def validar(catalogo, motores):
    if set(catalogo) != set(motores):
        raise ValueError("El catálogo debe incluir todos los motores")
    proyectos = {}
    for motor, grupos in catalogo.items():
        if not isinstance(grupos, dict) or not grupos:
            raise ValueError("Motor sin proyectos")
        for proyecto, servicios in grupos.items():
            if (
                proyecto in proyectos
                or not isinstance(servicios, list)
                or not servicios
                or len(set(servicios)) != len(servicios)
            ):
                raise ValueError("Usa alias únicos para proyectos y réplicas")
            if not all(re.fullmatch("[a-z][a-z0-9_-]{0,31}", x) for x in (motor, proyecto, *servicios)):
                raise ValueError("Alias no válido")
            proyectos[proyecto] = motor
    return proyectos


def grid(x, y, w=12, h=8):
    return {"x": x, "y": y, "w": w, "h": h}


def destino(expr, leyenda, ref="A", instant=False):
    return {"refId": ref, "expr": expr, "legendFormat": leyenda, "instant": instant, "range": not instant}


def selector(nombre, etiqueta, opciones):
    return {
        "name": nombre,
        "label": etiqueta,
        "type": "custom",
        "query": ",".join(opciones),
        "multi": False,
        "includeAll": False,
        "current": {},
        "options": [{"text": o, "value": o, "selected": False} for o in opciones],
    }


class Series:
    """Solo el lector común. Nunca mezclar working set y consumo con caché."""

    def __init__(self, filtro, motores):
        self.filtro = filtro
        s = f'{{motor=~"{motores}"}}'
        ok = PREFIJO + "success" + s
        edad = "(time() - " + PREFIJO + "timestamp_seconds" + s + ")"
        self.valido = (
            f"(({ok} == 1) and ({edad} >= 0) and ({edad} < 180) and on(motor) (count by(motor) ({ok}) == 1))"
        )

    def obtener(self, campo, tasa=False, uso=False):
        expr = PREFIJO + campo + self.filtro
        if tasa:
            expr = f"rate({expr}[5m])"
        if uso:
            expr += f" and ({PREFIJO}state{self.filtro} == 1) and ({PREFIJO}stats_success{self.filtro} == 1)"
        return f"({expr} and on(motor) {self.valido})"

    def trafico(self, campo):
        """Docker expone octetos y la vista de red usa bits por segundo."""
        return f"8 * ({self.uso(campo)})"

    def salud(self):
        return f"(({self.obtener('state')} != 1) * 0 + 4) or on(motor,proyecto,servicio) ({self.obtener('health')} + 0)"

    def uso(self, campo):
        return self.obtener(campo, tasa=campo.endswith("_total"), uso=True)


def indicador(modelo, i, titulo, expr, pos, ayuda, unidad="short", decimales=0):
    p = deepcopy(modelo)
    p.update(
        id=i, title=titulo, description=ayuda, gridPos=pos, targets=[destino(expr, titulo, instant=True)]
    )
    p["fieldConfig"]["defaults"].update(unit=unidad, decimals=decimales)
    p["options"]["text"]["valueSize"] = 30
    return p


def tabla(modelos, s, y, alto):
    # La clave compuesta evita unir, por ejemplo, dos servicios llamados redis.
    consultas = []
    columnas = [
        ("Estado", s.obtener("state")),
        ("Salud", s.salud()),
        ("CPU", s.uso("cpu_seconds_total")),
        ("RAM", s.uso("memory_bytes")),
        ("Reinicios", s.obtener("restarts_total")),
        ("Recreaciones", s.obtener("recreations_total")),
    ]
    renombrar = {"motor": "Motor", "proyecto": "Proyecto", "servicio": "Contenedor"}
    for index, (titulo, expr) in enumerate(columnas):
        ref = chr(65 + index)
        consulta = f'label_join(({expr}), "clave", "/", "motor", "proyecto", "servicio")'
        campos = "clave,motor,proyecto,servicio" if not index else "clave"
        consultas.append(dict(destino(f"max by({campos}) ({consulta})", titulo, ref, True), format="table"))
        renombrar["Value #" + ref] = titulo

    overrides = []

    def columna(nombre, **props):
        overrides.append(
            {
                "matcher": {"id": "byName", "options": nombre},
                "properties": [{"id": k, "value": v} for k, v in props.items()],
            }
        )

    columna(
        "Contenedor",
        links=[
            {
                "title": "Ver contenedor",
                "url": DETALLE
                + "${__data.fields.Proyecto}&var-contenedor=${__data.fields.Motor}/${__data.fields.Proyecto}/${__value.raw}",
            }
        ],
        **{"custom.width": 210},
    )
    columna(
        "Proyecto",
        links=[{"title": "Ver proyecto", "url": COMPOSE + "${__value.raw}"}],
        **{"custom.width": 155},
    )
    for nombre, i in [("Estado", 7), ("Salud", 8)]:
        columna(
            nombre,
            mappings=modelos[i]["fieldConfig"]["defaults"]["mappings"][:1],
            **{"custom.cellOptions": {"type": "color-text"}, "custom.width": 135},
        )
    columna("CPU", unit="suffix: vCPU", decimals=3)
    columna("RAM", unit="bytes", decimals=1)
    campos = ["servicio", "proyecto", "motor", *[f"Value #{ref}" for ref in "ABCDEF"]]
    return {
        "type": "table",
        "id": 120,
        "title": "Estado y consumo",
        "gridPos": grid(0, y, 24, alto),
        "description": "Pulsa un contenedor o proyecto para abrirlo. Solo réplicas catalogadas. CPU media de cinco minutos. RAM con caché. Los guiones indican falta de lectura. Reinicios y recreaciones desde el alta del lector.",
        "datasource": DS,
        "targets": consultas,
        "transformations": [
            {"id": "joinByField", "options": {"byField": "clave", "mode": "outerTabular"}},
            {
                "id": "organize",
                "options": {
                    "excludeByName": {
                        "clave": True,
                        "Time": True,
                        **{f"Time {i}": True for i in range(1, 7)},
                    },
                    "indexByName": {k: i for i, k in enumerate(campos)},
                    "renameByName": renombrar,
                },
            },
        ],
        "fieldConfig": {
            "defaults": {"noValue": "—", "custom": {"align": "auto", "filterable": True, "minWidth": 105}},
            "overrides": overrides,
        },
        "options": {
            "showHeader": True,
            "cellHeight": "sm",
            "sortBy": [{"displayName": "Proyecto", "desc": False}],
        },
    }


def historico(modelos, s, y, globales):
    leyenda = "{{proyecto}} / {{servicio}}" if globales else "{{servicio}}"
    lista = []
    for j, (titulo, campo, modelo) in enumerate(
        [
            ("CPU", "cpu_seconds_total", 11),
            ("RAM", "memory_bytes", 12),
            ("Red · entrada", "receive_bytes_total", 13),
            ("Red · salida", "transmit_bytes_total", 13),
            ("Disco · lectura", "read_bytes_total", 14),
            ("Disco · escritura", "written_bytes_total", 14),
        ]
    ):
        p = deepcopy(modelos[modelo])
        p.update(
            id=130 + j,
            title=titulo + " por contenedor",
            gridPos=grid(j % 2 * 12, y + j // 2 * 9, 12, 9),
            targets=[destino(s.trafico(campo) if modelo == 13 else s.uso(campo), leyenda)],
        )
        p["description"] = ("RAM con caché según Docker." if j == 1 else "Promedio de cinco minutos.") + (
            " Solo cuando es atribuible a la réplica. Los huecos no equivalen a cero."
            if j >= 2
            else " Solo réplicas activas con estadísticas vigentes."
        )
        config = p["fieldConfig"]
        config["overrides"] = []
        config["defaults"].update(
            links=LINKS[:1], noValue="Sin E/S atribuible" if j >= 4 else "Sin datos de uso"
        )
        config["defaults"]["custom"].update(fillOpacity=3, lineWidth=1 if globales else 2)
        p["options"]["legend"].update(showLegend=not globales)
        if globales:
            p["options"]["tooltip"]["maxHeight"] = 440
        lista.append(p)
    return lista


def totales(modelo, s, y, globales):
    resultado = []
    for i, (titulo, campo, unidad, dec) in enumerate(
        [
            ("CPU · 5 min", "cpu_seconds_total", "suffix: vCPU", 3),
            ("RAM con caché", "memory_bytes", "bytes", 1),
        ]
    ):
        expr = s.uso(campo)
        q = f"sum({expr}) and (count({expr}) == count({s.obtener('state')} == 1))"
        if globales:
            q += f' and (count({s.valido}) == count({PREFIJO}success{{motor=~"${{motor:regex}}"}}))'
        resultado.append(
            indicador(
                modelo,
                140 + i,
                titulo,
                q,
                grid(12 * i, y, 12, 3),
                "Suma de las réplicas activas de la selección con lectura válida. Sin total si falta uso de alguna réplica activa visible.",
                unidad,
                dec,
            )
        )
    return resultado


def global_docker(d, modelos, catalogo):
    antiguos = {p["id"]: p for p in d["panels"]}
    motor = d["templating"]["list"][0]
    proyecto = deepcopy(modelos["proyecto"])
    proyecto.update(
        regex="",
        query='label_values(homelab_docker_state{motor=~"${motor:regex}",proyecto=~"'
        + "|".join(sorted(catalogo))
        + '"}, proyecto)',
        multi=True,
        includeAll=True,
        current=deepcopy(motor["current"]),
        refresh=2,
    )
    servicio = deepcopy(modelos["servicio"])
    servicio.update(
        label="Contenedor", multi=True, includeAll=True, current=deepcopy(motor["current"]), refresh=2
    )
    d["templating"]["list"] = [motor, proyecto, servicio]
    d["description"] = (
        "Inventario global de Docker. La selección filtra el consumo y la tabla. El resumen general y las versiones se mantienen globales."
    )
    s = Series(
        '{motor=~"${motor:regex}",proyecto=~"${proyecto:regex}",servicio=~"${servicio:regex}"}',
        "${motor:regex}",
    )
    base = antiguos[101]
    lista = [antiguos[100]]
    for i, (titulo, campo) in enumerate(
        [
            ("Total", "containers"),
            ("En marcha", "running"),
            ("Detenidos", "exited"),
            ("Sonda fallida", "unhealthy"),
            ("Sin sonda", "unchecked"),
            ("Sin catálogo", "unmapped"),
        ]
    ):
        modelo = antiguos[103] if campo == "unhealthy" else base
        expr = base["targets"][0]["expr"].replace("homelab_docker_running", "homelab_docker_" + campo)
        lista.append(
            indicador(
                modelo,
                150 + i,
                titulo,
                expr,
                grid(i * 4, 1, 4, 3),
                "Todos los motores, sin filtros. Sin catálogo incluye los contenedores sin alias individual.",
            )
        )
    lista.append(fila(105, "Consumo de la selección", 4))
    lista.extend(totales(base, s, 5, True))
    for j, campo in enumerate(["cpu_seconds_total", "memory_bytes"]):
        for k in range(2):
            p = deepcopy(antiguos[108 + j])
            nombres = ["CPU", "RAM"]
            p["description"] = ["CPU media de cinco minutos.", "Memoria con caché."][
                j
            ] + " Solo contenedores activos con estadísticas vigentes."
            expr = s.uso(campo)
            p.update(id=106 + j + 2 * k, gridPos=grid(j * 12, 8 + 7 * k, 12, 7))
            if k:
                p["targets"] = [destino(f"topk(5, {expr})", "{{proyecto}} / {{servicio}}", instant=True)]
                p["fieldConfig"]["defaults"]["links"] = LINKS
            else:
                p.update(
                    title=nombres[j] + " por motor",
                    targets=[destino(f"sort_desc(sum by(motor) ({expr}))", "{{motor}}", instant=True)],
                )
                p["fieldConfig"]["defaults"]["links"] = [
                    {
                        "title": "Filtrar por motor",
                        "url": "/d/homelab-docker/vista?" + RANGO + "&var-motor=${__field.labels.motor}",
                    }
                ]
            lista.append(p)
    lista.append(fila(119, "Contenedores de la selección", 22))
    lista.append(tabla(modelos, s, 23, 14))
    lista.append(fila(121, "Histórico de la selección", 37))
    lista.extend(historico(modelos, s, 38, True))
    lista.append(fila(122, "Lectores e imágenes", 65))
    antiguos[111]["gridPos"] = grid(0, 66, 24, 7)
    lista.append(antiguos[111])
    if 112 in antiguos:
        antiguos[112]["gridPos"] = grid(0, 73, 24, 15)
        lista.append(antiguos[112])
    d["panels"] = lista


def compose(d, modelos, s, proyecto):
    d["templating"]["list"] = [proyecto]
    d["links"] = [l for l in d["links"] if l["title"] != "Contenedor"]
    d["description"] = "Todo el proyecto de Compose. Pulsa un contenedor para analizar solo esa réplica."
    lista = [fila(1, "Proyecto · $proyecto", 0)]
    for j, (expr, codigo) in enumerate(
        [(s.obtener("state"), 1), (s.obtener("state"), 0), (s.salud(), 0), (s.salud(), 3)]
    ):
        p = modelos[2 + j]
        lista.append(
            indicador(
                p,
                2 + j,
                p["title"],
                f"sum(({expr}) == bool {codigo})",
                grid(6 * j, 1, 6, 3),
                "Contenedores del proyecto con lectura vigente. Solo se evalúan las sondas en marcha.",
            )
        )
    lista.extend(totales(modelos[2], s, 4, False))
    lista.extend([tabla(modelos, s, 7, 11), fila(15, "Histórico · $proyecto", 18)])
    lista.extend(historico(modelos, s, 19, False))
    salud = deepcopy(modelos[16])
    salud.update(
        title="Salud por contenedor", gridPos=grid(0, 46, 24, 9), targets=[destino(s.salud(), "{{servicio}}")]
    )
    salud["fieldConfig"]["defaults"]["links"] = LINKS[:1]
    d["panels"] = lista + [salud]


def contenedor(d, modelos, s, proyecto):
    servidor, variable = d["templating"]["list"]
    d["description"] = (
        "Elige un proyecto y después uno de sus contenedores. El consumo de RAM de Docker incluye caché."
    )
    variable.update(
        query='query_result(group by(name,servicio) (label_join(present_over_time(homelab_docker_state{proyecto="${proyecto}"}[$__range]), "name", "/", "motor", "proyecto", "servicio")))',
        regex='/name="(?<value>[^"]+)".*servicio="(?<text>[^"]+)"/',
        description=d["description"],
    )
    d["templating"]["list"] = [servidor, proyecto, variable]
    d["links"].insert(
        3, dict(enlace("Ver proyecto", "motores"), url="/d/homelab-motores/vista?var-proyecto=${proyecto}")
    )
    paneles = {p["id"]: p for p in d["panels"]}
    for p in paneles.values():
        if p["gridPos"]["y"] >= 5:
            p["gridPos"]["y"] += 4
        for t in p.get("targets", []):
            t["expr"] = re.sub(
                r"homelab_docker_(?:state|memory_bytes|stats_success|cpu_seconds_total)\b",
                lambda m: m[0] + s.filtro,
                t["expr"],
            )
    paneles[8]["fieldConfig"]["overrides"] = []
    vincular(paneles[8], "Docker", LINKS[1:])
    vincular(paneles[8], "VM", [{"title": "Ver Docker", "url": "/d/homelab-docker/vista?" + RANGO}])

    def replica(expr):
        return f'(label_join(({expr}), "name", "/", "motor", "proyecto", "servicio") and on(name) label_replace(vector(1), "name", "${{contenedor}}", "", ".*"))'

    lectura = f"(({s.obtener('state')} != 1) * 0 + 2) or on(motor,proyecto,servicio) ({s.obtener('stats_success')} + 0)"
    for i, (modelo, expr) in enumerate(
        [
            (8, s.salud()),
            (9, s.obtener("restarts_total")),
            (10, s.obtener("recreations_total")),
            (20, lectura),
        ]
    ):
        p = deepcopy(modelos[modelo])
        p.update(
            id=201 + i,
            gridPos=grid(6 * i, 5, 6, 4),
            targets=[destino(replica(expr), p["title"], instant=True)],
        )
        d["panels"].append(p)
    for i, campo in [(4, "cpu_limit_cores"), (5, "memory_limit_bytes")]:
        p = paneles[i]
        p["targets"].append(destino(replica(s.obtener(campo) + " > 0"), "Límite", "B"))
        p["description"] += " Solo se dibuja el límite si hay una cuota positiva."
        p["options"]["legend"]["showLegend"] = True
    for i, campos in enumerate([("receive", "transmit"), ("read", "written")]):
        p = deepcopy(modelos[13 + i])
        p.update(id=205 + i, gridPos=grid(12 * i, 25, 12, 8))
        for t, campo in zip(p["targets"], campos, strict=True):
            contador = campo + "_bytes_total"
            t["expr"] = replica(s.trafico(contador) if i == 0 else s.uso(contador))
        p["description"] = (
            "Promedio de cinco minutos. Solo se muestra la transferencia atribuible al contenedor."
        )
        d["panels"].append(p)


def accesos(lote, catalogo, vm):
    estado = next(p for p in lote["invitado"]["panels"] if p["id"] == 1)
    for regla in estado["fieldConfig"]["overrides"]:
        for prop in regla["properties"]:
            if prop["id"] != "links":
                continue
            for link in prop["value"]:
                if "&var-motor=" in link["url"]:
                    motor = link["url"].split("&var-motor=")[1]
                    grupos = catalogo[motor]
                    if len(grupos) == 1:
                        proyecto = next(iter(grupos))
                        link.update(title="Docker Compose · " + proyecto, url=COMPOSE + proyecto)
                    else:
                        link.update(
                            title="Docker · " + motor,
                            url="/d/homelab-docker/vista?" + RANGO + "&var-motor=" + motor,
                        )
    for p in lote["resumen"]["panels"]:
        if p["id"] in (17, 18):
            p["fieldConfig"]["defaults"]["links"][0]["title"] = "Ver histórico de cAdvisor"
            for proyecto, servicios in catalogo[vm].items():
                for servicio in servicios:
                    url = DETALLE + proyecto + "&var-contenedor=" + f"{vm}/{proyecto}/{servicio}"
                    vincular(
                        p, proyecto + "-" + servicio + "-1", [{"title": "Analizar contenedor", "url": url}]
                    )


def desglosar_discos(nombre, dashboard):
    """Conservar filtros, leyendas y enlaces de los totales en las tres vistas."""
    detalle = nombre == "contenedor"
    ids = (206,) if detalle else (134, 135)
    paneles = dashboard["panels"]
    modelos = [p for p in paneles if p["id"] in ids]
    if len(modelos) != len(ids):
        raise ValueError("Faltan los paneles de E/S originales")
    if any(p["id"] in (207, 208, 160, 161, 162, 163) for p in paneles):
        raise ValueError("Ya existen paneles en el intervalo reservado")
    altura = modelos[0]["gridPos"]["h"]
    inicio = modelos[0]["gridPos"]["y"] + altura
    for p in paneles:
        if p["gridPos"]["y"] >= inicio:
            p["gridPos"]["y"] += altura * (1 if detalle else 2)
    for j, modelo in enumerate(modelos):
        modelo["description"] = (
            "Caudal total de los discos identificados, promediado en cinco minutos. "
            "Las capas de un mismo disco se cuentan una vez. Un hueco indica que faltan datos."
        )
        for i, (disco, titulo) in enumerate((("nvme", "NVMe"), ("hdd", "HDD"))):
            p = deepcopy(modelo)
            p["id"] = 207 + i if detalle else 160 + 2 * i + j
            p["title"] = modelo["title"].replace("Disco ·", titulo + " ·", 1)
            p["gridPos"].update(x=12 * (i if detalle else j), y=inicio + (0 if detalle else altura * i))
            p["description"] = (
                "E/S del disco virtual del sistema en NVMe." if i == 0 else "E/S del HDD de datos."
            ) + " Media de cinco minutos. Solo aparece cuando el lector obtiene un contador de ese disco."
            for t in p["targets"]:
                t["expr"], cambios = re.subn(
                    r"homelab_docker_(?=(?:read|written)_bytes_total\b)", f"homelab_docker_{disco}_", t["expr"]
                )
                if cambios != 1:
                    raise ValueError("Consulta de disco inesperada")
            paneles.append(p)
    paneles.sort(key=lambda p: (p["gridPos"]["y"], p["gridPos"]["x"]))


def generar(carpeta, catalogo):
    if carpeta.resolve().is_relative_to((BASE / "grafana").resolve()) or any(
        p.is_symlink() for p in carpeta.glob("*.json")
    ):
        raise ValueError("Usa una copia de laboratorio sin enlaces")
    lote = {
        k: json.loads((carpeta / (k + ".json")).read_text())
        for k in ("docker", "motores", "contenedor", "invitado", "resumen")
    }
    motores = lote["docker"]["templating"]["list"][0]["query"].split(",")
    proyectos = validar(catalogo, motores)
    d = lote["motores"]
    modelos = {p["id"]: p for p in d["panels"]}
    modelos.update({v["name"]: v for v in d["templating"]["list"]})
    proyecto = selector("proyecto", "Proyecto", sorted(proyectos))
    s = Series('{proyecto="${proyecto}"}', "|".join(motores))
    global_docker(lote["docker"], modelos, proyectos)
    compose(d, modelos, s, proyecto)
    contenedor(lote["contenedor"], modelos, s, proyecto)
    for nombre in ("docker", "motores", "contenedor"):
        desglosar_discos(nombre, lote[nombre])
    accesos(lote, catalogo, motores[0])
    for nombre, d in lote.items():
        d["panels"].sort(key=lambda p: (p["gridPos"]["y"], p["gridPos"]["x"]))
        (carpeta / (nombre + ".json")).write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("carpeta", type=Path)
    parser.add_argument("catalogo", type=Path)
    args = parser.parse_args()
    generar(args.carpeta, json.loads(args.catalogo.read_text()))
