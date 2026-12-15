#!/usr/bin/env python3
"""Genera un lote aislado a partir de las vistas de Grafana ya provisionadas."""

import argparse
import csv
import json
import re
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def enlace(titulo, uid):
    return {
        "type": "link",
        "title": titulo,
        "url": f"/d/homelab-{uid}/vista",
        "keepTime": True,
        "includeVars": False,
        "targetBlank": False,
        "icon": "dashboard",
    }


def fila(i, titulo, y):
    return {
        "id": i,
        "title": titulo,
        "type": "row",
        "collapsed": False,
        "panels": [],
        "gridPos": {"x": 0, "y": y, "w": 24, "h": 1},
    }


def indicador(modelo, i, titulo, ayuda, consulta, x, y, ancho, unidad="short"):
    p = deepcopy(modelo)
    p.update(id=i, title=titulo, description=ayuda, gridPos={"x": x, "y": y, "w": ancho, "h": 4})
    p["targets"][0].update(expr=consulta, legendFormat=titulo)
    p["fieldConfig"]["defaults"].update(unit=unidad, decimals=int(unidad == "bytes"))
    return p


def preparar(origen, motores):
    if (
        not motores
        or len(set(motores)) != len(motores)
        or not all(re.fullmatch("[a-z][a-z0-9_-]{0,31}", m) for m in motores)
    ):
        raise ValueError("Usa alias únicos de los lectores verificados")
    actual = json.loads((origen / "debian.json").read_text())
    if actual["title"] != "04 · Debian y Docker":
        raise ValueError("Se requiere la plantilla conjunta de Debian y Docker")
    vm, docker = deepcopy(actual), deepcopy(actual)
    panel = {p["id"]: p for p in actual["panels"]}
    variables = {v["name"]: v for v in actual["templating"]["list"]}
    vm.update(title="03b · VM Debian", description="Sistema operativo de la VM según Node Exporter.")
    vm["links"].insert(2, enlace("Docker", "docker"))
    vm["templating"]["list"] = [variables["montaje"]]
    ram = indicador(
        panel[12],
        33,
        "RAM disponible",
        "MemAvailable estimada por el kernel de Debian.",
        'node_memory_MemAvailable_bytes{job="node",host="debian"}',
        12,
        0,
        6,
        "bytes",
    )
    vm["panels"] = [panel[10], panel[11], ram, panel[13]]
    for i in [32, 1, 2, 3, 4, 14, 9]:
        p = deepcopy(panel[i])
        p["gridPos"]["y"] -= 18
        vm["panels"].append(p)

    docker.update(
        title="04 · Docker",
        uid="homelab-docker",
        description="Inventario por motor y recursos de réplicas catalogadas. Detalle de cAdvisor en la VM.",
    )
    docker["links"][2:2] = [enlace("VM Debian", "debian"), enlace("Docker Compose", "motores")]
    selector = {
        "name": "motor",
        "label": "Motor",
        "type": "custom",
        "query": ",".join(motores),
        "multi": True,
        "includeAll": True,
        "current": {"text": "Todos", "value": "$__all"},
        "options": [{"text": m, "value": m, "selected": False} for m in motores],
    }
    docker["templating"]["list"] = [selector]
    for nombre in ("servidor", "proyecto", "contenedor"):
        v = deepcopy(variables[nombre])
        v["label"] = "VM · " + v["label"]
        if nombre == "servidor":
            v["description"] = "Origen de cAdvisor para la sección de la VM Debian."
        docker["templating"]["list"].append(v)

    # La lista explícita permite detectar la pérdida completa de un lector.
    seleccion = '{motor=~"${motor:regex}"}'

    def metrica(campo):
        return "homelab_docker_" + campo + seleccion

    ok = metrica("success")
    edad = "(time() - " + metrica("timestamp_seconds") + ")"
    valido = f"({ok} == 1) and ({edad} >= 0) and ({edad} < 180) and on(motor) (count by(motor) ({ok}) == 1)"
    # Los totales cubren siempre TODOS los motores configurados, incluso si se filtra el detalle.
    todos = '{motor=~"' + "|".join(motores) + '"}'
    globales = valido.replace(seleccion, todos)
    n = len(motores)

    def total(campo):
        base = f"(homelab_docker_{campo}{todos} and ({globales}))"
        return f"sum({base}) and (count({base}) == {n})"

    cabecera = "Todos los motores configurados. Sin total si falta una fuente, se duplica o lleva 180 s sin actualizarse. "
    items = [
        ("En ejecución", "running", "Incluye servicios sin alias."),
        ("Detenidos", "exited", "Una tarea finalizada puede ser normal."),
        ("Sonda fallida", "unhealthy", "Solo contenedores en marcha con sonda fallida."),
        ("Sin sonda", "unchecked", "Activos sin comprobación de salud."),
    ]
    nombre = "motor" if n == 1 else "motores"
    paneles = [fila(100, f"Inventario global · {n} {nombre}", 0)]
    for k, (titulo, campo, ayuda) in enumerate(items):
        p = indicador(panel[12], 101 + k, titulo, cabecera + ayuda, total(campo), k * 6, 1, 6)
        p["gridPos"]["h"] = 3
        campos = p["fieldConfig"]["defaults"]
        campos["noValue"] = campos["mappings"][0]["options"]["result"]["text"] = "Sin total"
        if campo == "unhealthy":
            p["fieldConfig"]["defaults"].update(
                color={"mode": "thresholds"},
                thresholds={
                    "mode": "absolute",
                    "steps": [{"value": None, "color": "blue"}, {"value": 1, "color": "red"}],
                },
            )
        paneles.append(p)
    paneles.append(fila(105, "Consumo por motor", 4))
    for k, (titulo, campo, unidad, color) in enumerate(
        [
            ("Contenedores en marcha", "running", "short", "blue"),
            ("Sin catalogar", "unmapped", "short", "purple"),
            ("Top 5 · CPU", "cpu_seconds_total", "suffix: vCPU", "blue"),
            ("Top 5 · RAM", "memory_bytes", "bytes", "#0B939B"),
        ]
    ):
        p = deepcopy(panel[5])
        p.update(
            id=106 + k,
            title=titulo,
            gridPos={"x": (k % 2) * 12, "y": 5 if k < 2 else 12, "w": 12, "h": 7},
        )
        serie = metrica(campo)
        campos = p["fieldConfig"]["defaults"]
        campos.update(unit=unidad, decimals=[0, 0, 2, 1][k], color={"mode": "fixed", "fixedColor": color})
        url = COMPOSE + "${__field.labels.motor}"
        if k < 2:
            p["options"].update(namePlacement="top")
            expr = f"{serie} and ({valido})"
            leyenda = "{{motor}}"
            p["description"] = "Motor con lectura válida. " + (
                "Incluye todas las réplicas activas."
                if not k
                else "Tareas o contenedores sin alias. Quedan fuera de los rankings."
            )
        else:
            if k == 2:
                serie = f"rate({serie}[5m])"
            expr = (
                f"topk(5, {serie} and ({metrica('state')} == 1) and ({metrica('stats_success')} == 1) "
                f"and on(motor) ({valido}))"
            )
            leyenda = "{{motor}} · {{proyecto}} / {{servicio}}"
            url += "&var-proyecto=${__field.labels.proyecto}&var-servicio=${__field.labels.servicio}"
            p["description"] = "Solo réplicas activas con estadísticas. " + (
                "Promedio observado en cinco minutos."
                if k == 2
                else "Incluye caché. cAdvisor usa memoria de trabajo."
            )
        campos["links"] = [{"title": "Abrir Docker Compose", "url": url}]
        if k >= 2:
            campos["links"].insert(
                0,
                {
                    "title": "Abrir Contenedor",
                    "url": DETALLE
                    + "${__field.labels.motor}/${__field.labels.proyecto}/${__field.labels.servicio}",
                },
            )
        p["targets"][0].update(expr=expr, legendFormat=leyenda)
        paneles.append(p)
    recogida = deepcopy(panel[9])
    recogida.update(
        id=111,
        title="Estado de los lectores",
        description="Una lectura deja de ser válida al cabo de 180 s. Los huecos indican ausencia de datos.",
        gridPos={"x": 0, "y": 19, "w": 24, "h": 6},
    )
    recogida["targets"] = [
        {
            "refId": "A",
            "expr": f"{ok} and ({edad} >= 0) and ({edad} < 180)",
            "legendFormat": "{{motor}}",
            "instant": False,
            "range": True,
        }
    ]
    mapeo = recogida["fieldConfig"]["defaults"]["mappings"][0]["options"]
    mapeo["0"]["text"], mapeo["1"]["text"] = "Fallo", "Recibida"
    paneles.extend([recogida, fila(110, "VM Debian · cAdvisor", 25)])
    for i in [12, 5, 7, 31, 6, 8]:
        p = deepcopy(panel[i])
        if i == 12:
            p["gridPos"].update(x=0, y=26, w=24, h=3)
            p["title"] = "Visibles en la VM"
        else:
            p["gridPos"]["y"] += 24
        paneles.append(p)
    docker["panels"] = paneles
    # Conservar todas las expresiones, incluido el selector por prefijo de cAdvisor.
    originales = {(p["id"], t["refId"], t["expr"]) for p in actual["panels"] for t in p.get("targets", [])}
    nuevas = {
        (p["id"], t["refId"], t["expr"])
        for d in (vm, docker)
        for p in d["panels"]
        for t in p.get("targets", [])
    }
    if not originales <= nuevas:
        raise ValueError("Se perderían consultas del dashboard anterior")
    return {"debian": vm, "docker": docker}


def versiones(ruta):
    """Instantánea privada de imágenes. Mantener el CSV fuera de la carpeta de Grafana."""

    def campo(texto):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}", texto):
            raise ValueError("Revisar alias o etiqueta del inventario")
        return texto

    filas = []
    instantes = []
    with ruta.open(newline="") as fichero:
        for r in csv.DictReader(fichero):
            motor = campo(r["motor"])
            servicio = campo(r["servicio"] or "independiente")
            if r["proyecto"]:
                servicio = campo(r["proyecto"]) + " / " + servicio
            if r["replica"]:
                servicio += " · " + campo(r["replica"])
            instante = datetime.fromisoformat(r["fecha"]).astimezone(timezone.utc)
            instantes.append(instante)
            fecha = datetime.fromisoformat(r["creada_imagen"].replace("Z", "+00:00")).astimezone(timezone.utc)
            dias = (instante - fecha).days
            estado = {
                "digest coincidente": "Coincide",
                "construcción local": "Local",
                "sin correspondencia": "Sin plantilla",
                "pendiente de verificar": "Revisar",
                "ambiguo": "Ambiguo",
            }[r["comparación"]]
            etiqueta = (
                campo(r["etiqueta_git"])
                if r["digest_git"] and estado != "Local" and r["etiqueta_git"]
                else "—"
            )
            activo = {"running": "Activo", "exited": "Detenido"}.get(r["estado"], campo(r["estado"]))
            filas.append([motor, servicio, activo, etiqueta, estado, str(dias) if dias >= 0 else "—"])
    if not filas:
        raise ValueError("Inventario vacío")
    corte = min(instantes).strftime("%d/%m/%Y · %H:%M UTC")
    texto = [
        "**"
        + corte
        + "** · Inventario al inicio de la lectura. Incluye los detenidos y es independiente de los filtros.",
        "",
        "Motor | Servicio | Estado | Etiqueta en Git | Digest | Días",
        "---|---|---|---|---|---:",
    ]
    texto.extend(" | ".join(f) for f in sorted(filas))
    return {
        "id": 112,
        "title": "Imágenes y versiones",
        "type": "text",
        "description": "Días desde la creación de la imagen al corte. La etiqueta de Git puede ser mutable. El digest se compara con el del registro. La tabla no sigue el selector temporal.",
        "gridPos": {"x": 0, "y": 46, "w": 24, "h": 15},
        "options": {"mode": "markdown", "content": "\n".join(texto)},
    }


RANGO = "from=${__from}&to=${__to}"
COMPOSE = "/d/homelab-motores/vista?" + RANGO + "&var-motor="
DETALLE = "/d/homelab-contenedor/vista?" + RANGO + "&var-contenedor="


def vincular(panel, nombre, enlaces):
    panel["fieldConfig"]["overrides"].append(
        {
            "matcher": {"id": "byName", "options": nombre},
            "properties": [{"id": "links", "value": enlaces}],
        }
    )


def invitados(vista, mapa, motores):
    """El mapa se suministra en privado. Sin correspondencia no se ofrece un destino."""
    if not isinstance(mapa, dict) or set(mapa.values()) != set(motores) or len(mapa) != len(motores):
        raise ValueError("Se necesita un invitado por motor")
    estado = next(p for p in vista["panels"] if p["id"] == 1)
    estado["targets"][0]["legendFormat"] = "{{name}}"
    estado["description"] += " Pulsa el estado para abrir las vistas asociadas, si existen."
    for nombre, motor in mapa.items():
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}", nombre):
            raise ValueError("Nombre de invitado inválido")
        links = [{"title": "Docker Compose · " + motor, "url": COMPOSE + motor}]
        if nombre == "docker":  # La plantilla de Invitado identifica así la VM de Debian.
            links.insert(0, {"title": "VM Debian", "url": "/d/homelab-debian/vista?" + RANGO})
        vincular(estado, nombre, links)


def detalle(vista, compose):
    """Los nombres de cAdvisor no contienen barras. Las claves de Compose llevan dos."""
    servidor, contenedor = vista["templating"]["list"]
    # Hay una única VM con cAdvisor. Mantener var-servidor para los enlaces anteriores.
    servidor.update(label="VM · cAdvisor", hide=2)
    vista["description"] = (
        "Selecciona motor/proyecto/servicio para Docker o un nombre simple para cAdvisor. "
        "Pulsa Estado para volver al origen."
    )

    def clave(expr):
        return f'label_join({expr}, "name", "/", "motor", "proyecto", "servicio")'

    vm = 'container_memory_working_set_bytes{job="cadvisor",name!="",name!~".*/.*",instance="${servidor}"}'
    nombres = clave("present_over_time(homelab_docker_state[$__range])")
    contenedor.update(
        query=f"query_result(group by(name) ({nombres}) or group by(name) (present_over_time({vm}[$__range])))",
        regex='/name="([^"]+)"/',
        refresh=2,
        description=vista["description"],
    )
    # Un nombre simple mantiene los enlaces históricos y su definición de memoria.
    # Comparar la clave completa evita combinar réplicas homónimas de dos motores.
    elegido = 'label_replace(vector(1), "name", "${contenedor}", "", ".*")'
    motor = f'label_replace({elegido}, "motor", "$1", "name", "([^/]+)/[^/]+/[^/]+")'

    def replica(expr):
        return f"({clave(expr)} and on(name) {elegido})"

    def fuente(offset=""):
        ok = "homelab_docker_success" + offset
        edad = (
            "(time()" + (" - 3600" if offset else "") + " - homelab_docker_timestamp_seconds" + offset + ")"
        )
        return f"({ok} and ({edad} >= 0) and ({edad} < 180) and on(motor) (count by(motor) ({ok}) == 1))"

    def uso(expr, offset=""):
        return replica(
            f"{expr}{offset} and (homelab_docker_state{offset} == 1) "
            f"and (homelab_docker_stats_success{offset} == 1) and on(motor) ({fuente(offset)} == 1)"
        )

    cpu = uso("rate(homelab_docker_cpu_seconds_total[5m])")
    ram = uso("homelab_docker_memory_bytes")
    antes = uso("homelab_docker_memory_bytes", " offset 1h")
    # El lector solo emite memory_bytes al obtener estadísticas de una réplica activa.
    pico = replica("max_over_time(homelab_docker_memory_bytes[$__range])")
    texto_ram = "Docker incluye caché. Los nombres simples muestran memoria de trabajo de cAdvisor."
    paneles = {p["id"]: p for p in vista["panels"]}
    for i, expr in [(1, cpu), (2, ram), (3, pico), (4, cpu), (5, ram), (6, ram)]:
        p = paneles[i]
        if i in (1, 2, 3):
            p["gridPos"].update(w=6, x=i * 6)
        p["description"] = (
            "Uso en vCPU. Docker promedia cinco minutos y cAdvisor usa la ventana adaptativa."
            if i in (1, 4)
            else texto_ram
        )
        if i == 3:
            p["description"] += " Máximo registrado en el periodo, incluso si se detuvo después."
        if i == 6:
            p["description"] += " La comparación requiere datos una hora antes."
        for t in p["targets"]:
            original = t["expr"].replace('name=~"${contenedor:regex}"', 'name="${contenedor}"')
            t["expr"] = f"({original}) or {antes if t['refId'] == 'B' else expr}"
    paneles[5]["title"] = "RAM del contenedor"
    recogida = paneles[7]
    recogida.update(
        title="Recogida de métricas",
        description="Estado del lector. Un hueco indica que faltan datos vigentes.",
    )
    t = recogida["targets"][0]
    # Solo los nombres simples carecen de motor, incluso si el lector dejó de emitir.
    t["expr"] += f" and on() ({motor} and on(motor) vector(1))"
    recogida["targets"].append(
        dict(t, refId="B", expr=f"{fuente()} and on(motor) {motor}", legendFormat="{{motor}}")
    )
    estado = deepcopy(next(p for p in compose["panels"] if p["id"] == 7))
    estado.update(
        id=8,
        gridPos={"x": 0, "y": 1, "w": 6, "h": 4},
        description="Estado del proceso según Docker. En cAdvisor solo se confirma visibilidad. Pulsa para volver al origen.",
    )
    estado["fieldConfig"]["defaults"]["mappings"][0]["options"]["7"] = {
        "text": "Visible",
        "color": "blue",
        "index": 7,
    }
    t = estado["targets"][0]
    t.update(expr=replica(f"homelab_docker_state and on(motor) ({fuente()} == 1)"), legendFormat="Docker")
    estado["targets"].append(
        dict(t, refId="B", expr=f"({vm} and on(name) {elegido}) * 0 + 7", legendFormat="VM")
    )
    vincular(
        estado,
        "Docker",
        [
            {
                "title": "Abrir Docker Compose",
                "url": COMPOSE + "${__field.labels.motor}"
                "&var-proyecto=${__field.labels.proyecto}&var-servicio=${__field.labels.servicio}",
            }
        ],
    )
    vincular(
        estado,
        "VM",
        [
            {
                "title": "Abrir Docker",
                "url": "/d/homelab-docker/vista?"
                + RANGO
                + "&var-servidor=${servidor:percentencode}&var-contenedor=${contenedor:percentencode}",
            }
        ],
    )
    vista["panels"].insert(1, estado)
    vista["links"][2] = enlace("Docker", "docker")
    compose["links"].insert(
        3,
        dict(
            enlace("Contenedor", "contenedor"),
            url=("/d/homelab-contenedor/vista?var-contenedor=${motor}/${proyecto}/${servicio}"),
        ),
    )


def generar(carpeta, motores, contraste=None, mapa=None):
    if carpeta.resolve().is_relative_to((BASE / "grafana").resolve()):
        raise ValueError("Usa una copia de laboratorio fuera del provisioning")
    if (carpeta / "docker.json").exists() or any(p.is_symlink() for p in carpeta.glob("*.json")):
        raise ValueError("Usa un lote limpio, sin enlaces ni docker.json previo")
    lote = preparar(carpeta, motores)
    if contraste:
        lote["docker"]["panels"].append(versiones(contraste))
    for nombre in ("contenedor", "motores", "resumen", "invitado", "red"):
        d = json.loads((carpeta / (nombre + ".json")).read_text())
        if nombre != "contenedor":
            for link in d["links"]:
                if link.get("url") == "/d/homelab-debian/vista":
                    link["title"] = "VM Debian"
            d["links"].insert(2, enlace("Docker", "docker"))
        if nombre == "motores":
            disco = next(p for p in d["panels"] if p["id"] == 14)
            disco["fieldConfig"]["defaults"]["noValue"] = "Sin E/S atribuible"
            disco["description"] = (
                "Media de cinco minutos. Requiere dos lecturas del mismo contenedor activo y "
                "una única capa de E/S identificable. En algunos LXC Docker omite estos datos. "
                "Comprueba la recogida en Diagnóstico."
            )
        if nombre == "resumen":
            for p in d["panels"]:
                if p["title"] == "Docker · visibles":
                    p["title"] = "Docker · VM"
                    p["fieldConfig"]["defaults"]["links"][0]["url"] = p["fieldConfig"]["defaults"]["links"][
                        0
                    ]["url"].replace("homelab-debian", "homelab-docker")
        lote[nombre] = d
    detalle(lote["contenedor"], lote["motores"])
    if mapa is not None:
        invitados(lote["invitado"], mapa, motores)
    for nombre, d in lote.items():
        (carpeta / (nombre + ".json")).write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("carpeta", type=Path)
    parser.add_argument("motores", nargs="+")
    parser.add_argument("--contraste", type=Path)
    parser.add_argument("--invitados", type=Path)
    args = parser.parse_args()
    generar(
        args.carpeta,
        args.motores,
        args.contraste,
        json.loads(args.invitados.read_text()) if args.invitados else None,
    )
