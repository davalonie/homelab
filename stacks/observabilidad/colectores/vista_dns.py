"""Genera 06b y añade su enlace a la copia de 06 del mismo lote."""

import json
import sys
from copy import deepcopy
from pathlib import Path

STACK = Path(__file__).resolve().parents[1]
FILTRO = '{job="docker-local",servicio="pihole"}'
ORIGEN = 'up{job="docker-local"}'
NOMBRE = "homelab-dns"


def metrica(campo):
    return "homelab_pihole_" + campo + FILTRO


EDAD = f'(time() - {metrica("timestamp_seconds")})'
VALIDA = (
    f'({metrica("success")} * ({EDAD} >= bool 0) * ({EDAD} < bool 150)'
    f' * on(job,instance) group_left {ORIGEN})'
)
ESTADO = f'({VALIDA} or on(job,instance) (0 * {ORIGEN} - 1))'


def valor(k):
    return f'({metrica(k)} and ({VALIDA} == 1))'


def ratio(k):
    return f'(100 * {valor(k)} / ({metrica("queries")} > 0))'


def enlace(nombre, uid):
    return {'type': "link", 'title': nombre, 'url': f"/d/{uid}/vista", 'keepTime': True,
                'includeVars': False, 'targetBlank': False, 'icon': "dashboard"}


def build():
    vista = json.loads((STACK / "opcionales/sql.json").read_bytes())
    modelos = {p["id"]: p for p in vista.pop("panels")}
    vista.update(uid=NOMBRE, title="06b · DNS", panels=[], description=(
        "Pi-hole · actividad agregada de FTL. El rango de Grafana selecciona las muestras "
        "del resumen. No se guardan clientes, nombres de dominio ni consultas individuales."
    ))
    vista["links"] = vista["links"][:2] + [enlace("Red", "homelab-red"),
                                            enlace("Disponibilidad · Kuma", "homelab-kuma")]
    estados = {"-1": ("Sin fuente", "gray"), "0": ("Fallida", "red"), "1": ("Recibida", "green")}
    ayuda = ("Una lectura fallida o de 150 s de antigüedad oculta los valores. "
             "La disponibilidad del servicio se comprueba por separado en Kuma.")
    periodo = ("Resumen móvil de FTL en cada instante. El selector de tiempo cambia el tramo "
               "visible. No se deben sumar las muestras entre sí.")

    def panel(pid, modelo, titulo, caja, series, detalle, unidad="locale", decimales=0):
        p = deepcopy(modelos[modelo])
        x, y, w, h = caja
        p.update(id=pid, title=titulo, description=detalle, gridPos={'x': x, 'y': y, 'w': w, 'h': h})
        if series:
            p["fieldConfig"]["overrides"] = []
            d = p["fieldConfig"]["defaults"]
            d.update(unit=unidad, decimals=decimales, noValue="Sin datos")
            d["mappings"] = []
            if pid in (1, 12):
                d["mappings"] = [{'type': "value", 'options': {
                    k: {'text': t, 'color': c, 'index': i} for i, (k, (t, c)) in enumerate(estados.items())
                }}]
                d["noValue"] = "Sin fuente"
            if modelo == 9:
                d["color"]["fixedColor"] = {2: "blue", 4: "orange", 6: "purple"}.get(pid, "#0B939B")
            p["targets"] = [dict(p["targets"][0], refId=chr(65+i), expr=expr, legendFormat=alias)
                            for i, (alias, expr) in enumerate(series)]
        vista["panels"].append(p)

    panel(20, 20, "Pi-hole · resumen de FTL", (0, 0, 24, 1), [], periodo)
    panel(1, 9, "Recogida", (0, 1, 4, 3), [("Estado", ESTADO)], ayuda)
    panel(2, 9, "Consultas/s", (4, 1, 4, 3), [("Consultas/s", valor("queries_per_second"))],
          "Frecuencia media comunicada por FTL.", "none", 2)
    panel(3, 9, "Consultas", (8, 1, 4, 3), [("Consultas", valor("queries"))], periodo)
    panel(4, 9, "Bloqueadas", (12, 1, 4, 3), [("Bloqueadas", ratio("blocked"))], periodo, "percent", 1)
    panel(5, 9, "Desde caché", (16, 1, 4, 3), [("Caché", ratio("cached"))], periodo, "percent", 1)
    panel(6, 9, "Dominios únicos", (20, 1, 4, 3), [("Dominios", valor("unique_domains"))], periodo)
    panel(7, 5, "Demanda · consultas por segundo", (0, 4, 12, 7),
          [("Consultas/s", valor("queries_per_second"))], "Media de FTL recogida cada minuto.", "qps", 2)
    panel(8, 5, "Consultas bloqueadas (%)", (12, 4, 12, 7),
          [("Bloqueadas", ratio("blocked"))], periodo, "percent", 2)
    panel(21, 20, "Resolución y diagnóstico", (0, 11, 24, 1), [], periodo)
    panel(9, 5, "Resolución · consultas", (0, 12, 12, 7),
          [("Desde caché", valor("cached")), ("Bloqueadas", valor("blocked")),
           ("Reenviadas", valor("forwarded"))], periodo)
    panel(10, 5, "Respuestas fallidas o rechazadas", (12, 12, 12, 7),
          [("SERVFAIL", valor("servfail")), ("REFUSED", valor("refused"))],
          "Fallos del servidor o respuestas rechazadas por política. " + periodo)
    panel(11, 5, "Dominio inexistente · NXDOMAIN", (0, 19, 12, 6),
          [("NXDOMAIN", valor("nxdomain"))], "Puede ser una respuesta DNS normal. " + periodo)
    panel(12, 7, "Estado de la recogida", (12, 19, 12, 6), [("Pi-hole", ESTADO)], ayuda)
    return vista


def vincular(red):
    if red["uid"] != "homelab-red":
        raise ValueError("Se requiere la vista de red")
    link = enlace("DNS", NOMBRE)
    if not any(x.get("url") == link["url"] for x in red["links"]):
        red["links"].insert(2, link)
    return red


if __name__ == "__main__":
    carpeta = Path(sys.argv[1])
    red = carpeta / "red.json"
    for archivo, obj in ((carpeta / "dns.json", build()), (red, vincular(json.loads(red.read_bytes())))):
        archivo.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
