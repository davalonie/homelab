"""Genera las vistas opcionales sobre las métricas acotadas del canal apps-local."""

import json
import os
import re
import sys
from copy import deepcopy
from pathlib import Path

from envio.actividad import CATALOGO
from envio.aplicaciones import ADMIN, PROXY, SEGURIDAD
from vista_dns import STACK, enlace

BASE = json.loads((STACK / "opcionales/sql.json").read_bytes())
MODELOS = {p["id"]: p for p in BASE["panels"]}
TITULOS = {
    "proxy": "06c · Proxy inverso",
    "seguridad": "08b · Seguridad de RustDesk",
    "registro-rd": "08d · Registro de actividad",
    "nginx": "08c · Nginx",
    "vpn": "06d · VPN",
    "multimedia": "11 · Multimedia",
    "gestion": "11b · Gestión multimedia",
    "descargas": "11c · Descargas",
    "aplicaciones": "12 · Aplicaciones",
    "identidad": "13 · Identidad y seguridad",
    "logs": "14 · Logs y diagnóstico",
}
ESTADO = {0: ("Fallo", "red"), 1: ("Correcto", "green")}
BINARIO = {0: ("No", "orange"), 1: ("Sí", "green")}
FRESCO = '((homelab_app_success == 1) and (time()-homelab_app_timestamp_seconds >= 0) and (time()-homelab_app_timestamp_seconds < 150) and on() (up{job="apps-local"} == 1))'
AYUDA = "Una lectura caduca a los 150 s. El estado de la recogida es independiente de la disponibilidad en Kuma."
HTTP = "http_.*"
SVC = "{{servicio}}"
LEYENDA = "{{servicio}} · {{campo}}"


def dato(s, k, ritmo=False):
    m = f'homelab_app_valor{{servicio=~"{s}",campo=~"{k}"}}'
    if ritmo:
        ventana = "12m" if s == "mongo" else "5m"
        m = f"rate({m}[{ventana}])"
    return f"({m} and on(servicio) {FRESCO})"


def suma(s, k, ritmo=False):
    return "sum(" + dato(s, k, ritmo) + ")"


def activo(s):
    return f'(homelab_app_success{{servicio=~"{s}"}} and (time()-homelab_app_timestamp_seconds < 150) and on() (up{{job="apps-local"}} == 1))'


def motor(s, k, rate=False):
    m = f'homelab_docker_{k}{{servicio=~"{s}"}}'
    if rate:
        m = f"rate({m}[5m])"
    return f"({m} and on(motor) (time()-homelab_docker_timestamp_seconds < 150) and on(motor) (homelab_docker_success==1))"


def link(k):
    return enlace(TITULOS[k], "homelab-" + k)


class Vista:
    def __init__(self, k, descripcion, links=()):
        self.d = deepcopy(BASE)
        self.d.update(
            uid="homelab-" + k,
            title=TITULOS[k],
            panels=[],
            description=descripcion,
            links=self.d["links"][:2] + [link(l) for l in links],
        )
        self.y = 0
        self.fila(
            {
                "proxy": "Caddy · actividad en 5 min",
                "seguridad": "Accesos y auditoría de RD Panel",
                "registro-rd": "Actividad de RustDesk y Nginx",
                "nginx": "Nginx · web y API de RustDesk",
                "vpn": "Tailscale · router de subred",
                "multimedia": "Bibliotecas de vídeo y música",
                "gestion": "Solicitudes e indexadores",
                "descargas": "Descargas y VPN",
                "aplicaciones": "Servicios y dependencias",
                "identidad": "Authentik · accesos y salud",
                "logs": "Reglas y señales de recogida",
            }[k]
        )

    def nuevo(self, modelo, titulo, x, w, h, descripcion=""):
        p = deepcopy(MODELOS[modelo])
        p.update(
            id=len(self.d["panels"]) + 1,
            gridPos=dict(x=x, y=self.y, w=w, h=h),
            title=titulo,
            description=descripcion,
        )
        self.d["panels"].append(p)
        return p

    def fila(self, titulo):
        self.nuevo(20, titulo, 0, 24, 1)
        self.y += 1

    def bloque(self, *items, stat=False):
        w = 24 // len(items)
        h = 3 if stat else 8
        for i, item in enumerate(items):
            nombre, consulta, unidad, *opt = item
            detalle = opt[0] if opt else AYUDA
            p = self.nuevo(9 if stat else 5, nombre, i * w, w, h, detalle)
            defaults = p["fieldConfig"]["defaults"]
            p["fieldConfig"]["overrides"] = []
            defaults.update(
                unit="none" if unidad == "short" and stat else unidad,
                decimals=0 if unidad in ("short", "d") else 2,
                noValue="Sin datos",
                mappings=[],
            )
            if stat:
                defaults["color"] = {
                    "mode": "fixed",
                    "fixedColor": ["#0B939B", "blue", "purple", "orange"][i % 4],
                }
                if len(opt) > 1:
                    defaults["mappings"] = [
                        {
                            "type": "value",
                            "options": {
                                str(k): dict(text=t, color=c, index=k)
                                for k, (t, c) in opt[1].items()
                            },
                        }
                    ]
                    defaults["noValue"] = "Sin señal"
                    p["options"]["text"]["valueSize"] = 22
            else:
                defaults["custom"].update(spanNulls=False, fillOpacity=8, lineWidth=2)
            if isinstance(consulta, str):
                consulta = [(nombre if stat else SVC, consulta)]
            p["targets"] = [
                dict(p["targets"][0], refId=chr(65 + j), expr=expr, legendFormat=alias)
                for j, (alias, expr) in enumerate(consulta)
            ]
        self.y += h

    def indicadores(self, *items):
        self.bloque(*items, stat=True)

    def recursos(self, servicios, contenedores):
        self.fila("Recogida y recursos de Docker")
        self.bloque(
            ("Lectura correcta · 1 sí, 0 fallo", activo(servicios), "short"),
            (
                "Duración de la lectura",
                dato(servicios, "segundos"),
                "s",
                "Incluye las consultas locales del lector.",
            ),
        )
        self.bloque(
            ("CPU por contenedor", motor(contenedores, "cpu_seconds_total", True), "cores"),
            ("RAM por contenedor", motor(contenedores, "memory_bytes"), "bytes"),
        )

    def kuma(self, nombres):
        self.fila("Disponibilidad · Uptime Kuma")

        def q(m):
            return f'({m}{{job="kuma",servicio=~"{nombres}"}} and on(job,instance) (up{{job="kuma"}} == 1))'

        self.bloque(
            (
                "Estado de los monitores",
                q("monitor_status"),
                "short",
                "1 disponible, 0 caído, 2 pendiente, 3 mantenimiento. Un monitor sin muestras no cuenta como caída.",
            ),
            ("Tiempo de respuesta", q("monitor_response_time"), "ms"),
        )


def proxy():
    v = Vista(
        "proxy", "Caddy · tráfico de los servicios conocidos en ventanas de 5 min", ["vpn", "logs"]
    )
    v.d["links"] += [enlace("Red", "homelab-red"), enlace("DNS", "homelab-dns")]
    total = suma(HTTP, "c[2345]", True)
    hist = "sum by(le) (rate(homelab_app_ttfb_seconds_bucket[5m]) and on(servicio) " + FRESCO + ")"

    def pct(n):
        return f"histogram_quantile({n},{hist})"

    media = suma(HTTP, "primero", True) + " / (" + suma(HTTP, "respuestas", True) + " > 0)"
    v.indicadores(
        ("Recogida", activo("caddy"), "short", AYUDA, ESTADO),
        (
            "Peticiones/s",
            total,
            "reqps",
            "Respuestas 2xx a 5xx. Los cambios de protocolo se muestran aparte.",
        ),
        ("Errores 5xx", f"100 * {suma(HTTP, 'c5', True)} / ({total} > 0)", "percent"),
        (
            "Primer byte p95",
            pct(0.95),
            "s",
            "Estimación por histograma conjunto de todos los servicios.",
        ),
    )
    v.bloque(
        (
            "Peticiones por segundo",
            [(SVC, "sum by(servicio) (" + dato(HTTP, "c[2345]", True) + ")")],
            "reqps",
        ),
        (
            "Familias de respuesta",
            [(str(i) + "xx", suma(HTTP, "c" + str(i), True)) for i in range(2, 6)],
            "reqps",
        ),
    )
    v.bloque(
        (
            "Tiempo al primer byte",
            [("Media", media), ("p95", pct(0.95)), ("p99", pct(0.99))],
            "s",
            "Tiempo hasta el inicio de la respuesta en Caddy. Incluye la espera del servicio. Los percentiles se estiman con cubos de hasta 10 s.",
        ),
        ("Tráfico HTTP", [(k, "8 * " + suma(HTTP, k, True)) for k in ("entrada", "salida")], "bps"),
    )
    v.fila("Errores y certificados")
    v.bloque(
        (
            "Servicios con más 4xx y 5xx",
            [(SVC, "topk(5,sum by(servicio) (" + dato(HTTP, "c4|c5", True) + ") > 0)")],
            "reqps",
            "Solo aparecen servicios con errores en la ventana.",
        ),
        (
            "Errores del manejador",
            dato(HTTP, "errores", True),
            "ops",
            "Errores que declara el manejador de Caddy. Una respuesta 5xx no implica por sí sola que haya fallado el enlace con el servidor.",
        ),
    )
    v.bloque(
        (
            "Caducidad según Kuma",
            'monitor_cert_days_remaining{job="kuma"} and on(job,instance) (up{job="kuma"} == 1)',
            "d",
        ),
        (
            "Certificados válidos · 1 sí, 0 no",
            'monitor_cert_is_valid{job="kuma"} and on(job,instance) (up{job="kuma"} == 1)',
            "short",
        ),
    )
    for p in v.d["panels"]:
        if p["title"] in (
            "Peticiones por segundo",
            "Servicios con más 4xx y 5xx",
            "Errores del manejador",
        ):
            p["fieldConfig"]["defaults"]["links"] = [
                dict(
                    title="Eventos de este servicio",
                    url="/d/homelab-logs/vista?${__url_time_range}&var-servicio=${__field.labels.servicio}",
                )
            ]
    v.fila("Respuesta y duración completa")

    def duracion(tipo):
        return (
            suma("caddy", tipo + "_s", True) + " / (" + suma("caddy", tipo + "_n", True) + " > 0)"
        )

    v.bloque(
        (
            "Primer byte por servicio",
            [
                (
                    SVC,
                    "sum by(servicio) ("
                    + dato(HTTP, "primero", True)
                    + ") / (sum by(servicio) ("
                    + dato(HTTP, "respuestas", True)
                    + ") > 0)",
                )
            ],
            "s",
            "Media en cinco minutos. Solo se muestra si hay respuestas.",
        ),
        (
            "Duración completa",
            [
                (titulo, duracion(k))
                for titulo, k in [
                    ("Otras respuestas", "normal"),
                    ("101 · Cambio de protocolo", "cambio"),
                    ("206 · Contenido parcial", "parcial"),
                ]
            ],
            "s",
            "Media de las peticiones finalizadas. El tiempo puede incluir sesiones persistentes o transferencias largas. Los códigos 101 y 206 se calculan por separado.",
        ),
    )
    return v


def vpn():
    v = Vista("vpn", "Tailscale · perspectiva del router de subred", ["proxy"])
    v.d["links"] += [enlace("Red", "homelab-red")]

    def d(k):
        return dato("tailscale", k)

    v.indicadores(
        ("Recogida", activo("tailscale"), "short", AYUDA, ESTADO),
        ("En marcha", d("activo"), "short", "Estado del proceso local.", BINARIO),
        ("Pares conocidos", d("conocidos"), "short"),
        ("En línea", d("online"), "short", "Pares visibles para el router, sin identificadores."),
    )
    for sentido in ["entrada", "salida"]:
        v.bloque(
            (
                sentido.capitalize() + " por ruta",
                [
                    (t, "8 * " + dato("tailscale", sentido + "_" + k, True))
                    for k, t in [("directa", "Directa"), ("derp", "DERP"), ("relay", "Otros relés")]
                ],
                "bps",
                "Tráfico del router. Los enlaces entre otros clientes requieren telemetría en sus extremos.",
            ),
            (
                "Rutas" if sentido == "entrada" else "Pares visibles",
                [
                    (k.capitalize(), d(k))
                    for k in (
                        ["anunciadas", "aprobadas"]
                        if sentido == "entrada"
                        else ["conocidos", "online"]
                    )
                ],
                "short",
            ),
        )
    v.bloque(
        ("Paquetes descartados", dato("tailscale", "descartados", True), "pps"),
        ("Avisos locales", d("avisos"), "short"),
    )
    return v


def identidad():
    v = Vista(
        "identidad", "Authentik · actividad agregada y salud del proveedor", ["proxy", "logs"]
    )

    def d(k):
        return dato("identidad", k)

    v.indicadores(
        ("Recogida", activo("identidad"), "short", AYUDA, ESTADO),
        ("Accesos · 24 h", d("logins"), "short"),
        ("Fallos · 24 h", d("fallos"), "short"),
        ("Workers", d("workers"), "short"),
    )
    v.bloque(
        (
            "Autenticaciones · últimas 24 h",
            [("Correctas", d("logins")), ("Fallidas", d("fallos"))],
            "short",
            "Recuento móvil en el registro de eventos de Authentik.",
        ),
        ("Tareas en cola", d("cola"), "short"),
    )
    v.bloque(
        (
            "Duración media HTTP",
            [
                (
                    "Servidor",
                    dato("identidad", "segundos", True)
                    + " / ignoring(campo) ("
                    + dato("identidad", "peticiones", True)
                    + " > 0)",
                )
            ],
            "s",
        ),
        ("Peticiones al servidor", dato("identidad", "peticiones", True), "reqps"),
    )
    v.bloque(
        ("PostgreSQL · conexiones", d("conexiones"), "short"),
        ("PostgreSQL · tamaño", d("bytes"), "bytes"),
    )
    v.kuma("Authentik")
    return v


def multimedia():
    v = Vista(
        "multimedia", "Bibliotecas de vídeo y música", ["gestion", "descargas", "aplicaciones"]
    )
    v.indicadores(
        ("Películas", dato("jellyfin", "peliculas"), "short"),
        ("Episodios", dato("jellyfin", "episodios"), "short"),
        ("Pistas", dato("navidrome", "pistas"), "short"),
        ("Álbumes", dato("navidrome", "albumes"), "short"),
    )
    v.bloque(
        (
            "Jellyfin · catálogo",
            [
                ("Películas" if k == "peliculas" else "Episodios", dato("jellyfin", k))
                for k in ("peliculas", "episodios")
            ],
            "short",
        ),
        (
            "Navidrome · catálogo",
            [
                ("Álbumes" if k == "albumes" else k.capitalize(), dato("navidrome", k))
                for k in ("pistas", "albumes", "artistas")
            ],
            "short",
        ),
    )
    v.recursos("jellyfin|requiem|aurral|navidrome", "jellyfin|music|aurral|navidrome")
    v.kuma("Jellyfin|Requiem")
    return v


def gestion():
    v = Vista("gestion", "Solicitudes, colas e indexadores", ["multimedia", "descargas"])
    v.indicadores(
        ("Solicitudes", dato("seerr", "total"), "short"),
        ("Pendientes", dato("seerr", "pending"), "short"),
        ("En proceso", dato("seerr", "processing"), "short"),
        ("Disponibles", dato("seerr", "available"), "short"),
    )
    v.bloque(
        ("Colas de descarga", dato("radarr|sonarr", "cola"), "short"),
        ("Pendientes en biblioteca", dato("radarr|sonarr", "pendientes"), "short"),
    )
    v.bloque(
        ("Alertas de salud", dato("radarr|sonarr|prowlarr", "salud"), "short"),
        (
            "Cola con errores o avisos",
            [(LEYENDA, dato("radarr|sonarr", "errores|avisos"))],
            "short",
            "Indicadores binarios de la cola de cada servicio.",
        ),
    )
    v.bloque(
        (
            "Bazarr · subtítulos pendientes",
            [("Episodios", dato("bazarr", "series")), ("Películas", dato("bazarr", "peliculas"))],
            "short",
        ),
        (
            "Prowlarr · estados de indexadores",
            dato("prowlarr", "indexadores"),
            "short",
            "Número de entradas devueltas por indexerstatus.",
        ),
    )
    v.recursos(*["seerr|sonarr|radarr|prowlarr|bazarr"] * 2)
    return v


def descargas():
    v = Vista(
        "descargas",
        "Descargas · ruta de red y actividad de los contenedores",
        ["gestion", "multimedia"],
    )
    s = "qbittorrent|flaresolverr"
    v.indicadores(
        (
            "Gluetun activo",
            dato("gluetun", "activo"),
            "short",
            "Estado del contenedor. No certifica el estado del túnel.",
            BINARIO,
        ),
        (
            "Red compartida",
            dato("gluetun", "compartida"),
            "short",
            "Indica si qBittorrent comparte el espacio de red de Gluetun.",
            BINARIO,
        ),
        (
            "API de qBittorrent",
            dato("qbittorrent", "api"),
            "short",
            "Acceso sin credenciales del lector al resumen de transferencias.",
            BINARIO,
        ),
        ("FlareSolverr", activo("flaresolverr"), "short", AYUDA, ESTADO),
    )
    v.bloque(
        (
            "Entrada",
            [(SVC, "8 * " + motor(s, "receive_bytes_total", True))],
            "bps",
            "Tráfico completo del contenedor. No implica uso de VPN.",
        ),
        ("Salida", [(SVC, "8 * " + motor(s, "transmit_bytes_total", True))], "bps"),
    )
    v.bloque(
        ("Lectura de disco", motor(s, "read_bytes_total", True), "Bps"),
        ("Escritura de disco", motor(s, "written_bytes_total", True), "Bps"),
    )
    v.bloque(
        (
            "qBittorrent · guardados",
            dato("qbittorrent", "guardados"),
            "short",
            "Recuentos de estados persistidos. Pueden incluir elementos detenidos.",
        ),
        (
            "Gluetun y red compartida",
            [
                ("En marcha", dato("gluetun", "activo")),
                ("Red compartida", dato("gluetun", "compartida")),
            ],
            "short",
            "Señales locales de Docker. No verifican la ruta de salida.",
        ),
    )
    v.recursos(s, s)
    return v


def aplicaciones():
    v = Vista(
        "aplicaciones",
        "Immich, Overleaf y Vaultwarden · actividad y dependencias",
        ["multimedia", "proxy"],
    )
    v.indicadores(
        ("Immich", activo("immich"), "short", AYUDA, ESTADO),
        ("Elementos", dato("immich", "elementos"), "short"),
        ("Overleaf", activo("overleaf"), "short", AYUDA, ESTADO),
        ("Vaultwarden", activo("vaultwarden"), "short", AYUDA, ESTADO),
    )
    v.bloque(
        ("Immich · tamaño de PostgreSQL", dato("immich", "bytes"), "bytes"),
        ("Immich · conexiones", dato("immich", "conexiones"), "short"),
    )
    v.bloque(
        ("Vaultwarden · adjuntos", dato("vaultwarden", "adjuntos"), "short"),
        (
            "RAM de las dependencias",
            [
                (
                    "{{proyecto}} · {{servicio}}",
                    motor("redis|mongo|database|immich-machine-learning", "memory_bytes")
                    + ' and on(proyecto) homelab_docker_memory_bytes{proyecto=~"immich|overleaf"}',
                )
            ],
            "bytes",
        ),
    )
    v.fila("MongoDB y cachés")
    db = "redis_immich|redis_overleaf|mongo"
    v.bloque(
        (
            "Conexiones actuales",
            dato(db, "clientes"),
            "short",
            "Incluye al propio lector. MongoDB se actualiza cada cinco minutos.",
        ),
        (
            "Memoria",
            dato(db, "memoria"),
            "bytes",
            "Memoria residente de MongoDB cada cinco minutos y memoria usada en las cachés.",
        ),
    )
    v.bloque(
        (
            "MongoDB · operaciones/s",
            dato("mongo", "operaciones", True),
            "ops",
            "Media en 12 minutos de consultas, inserciones, cambios y eliminaciones. Lecturas cada cinco minutos.",
        ),
        ("Cachés · comandos/s", dato("redis_immich|redis_overleaf", "comandos", True), "ops"),
    )
    v.recursos("immich|overleaf|vaultwarden|" + db, "immich-server|sharelatex|vaultwarden")
    v.kuma("Immich|Overleaf|Vaultwarden")
    return v


def logs():
    v = Vista(
        "logs",
        "Diagnóstico · alertas de Prometheus y eventos de Caddy, RustDesk y Nginx",
        ["proxy", "identidad", "seguridad", "nginx", "registro-rd"],
    )
    v.d["templating"]["list"] = [
        dict(
            name="servicio",
            label="Servicio",
            type="custom",
            multi=False,
            includeAll=True,
            allValue=".*",
            current={"text": "Todos", "value": "$__all"},
            query=",".join(["caddy"] + ["http_" + k for k in PROXY] + list(SEGURIDAD)),
        )
    ]
    v.indicadores(
        ("Destinos disponibles", "sum(up)", "short"),
        ("Lectores válidos", "count(" + FRESCO + ") or (0 * sum(up))", "short"),
        ("Alertas pendientes", 'count(ALERTS{alertstate="pending"}) or (0 * sum(up))', "short"),
        ("Alertas activas", 'count(ALERTS{alertstate="firing"}) or (0 * sum(up))', "short"),
    )
    v.bloque(
        (
            "Recogida · 1 disponible, 0 fallo",
            [("{{job}} · {{host}}", "min by(job,host) (up)")],
            "short",
        ),
        (
            "Alertas por regla",
            [
                (
                    "{{alertname}} · {{alertstate}}",
                    'count by(alertname,alertstate) (ALERTS) or label_replace(0 * sum(up),"alertname","Sin alertas","job",".*")',
                )
            ],
            "short",
            "Solo se evalúan reglas locales. No hay envío de notificaciones.",
        ),
    )
    registro(v, "Eventos por servicio", "$servicio")
    return v


PATRON = ' | pattern "<componente> · <categoria> · <resultado> · <origen> · <_> · <mensaje>"'
# Grafana interpreta ANSI en las líneas de Loki. Aplicar el color después de
# filtrar, solo al nivel, y restablecerlo antes del componente y del mensaje.
GRAVEDAD = (
    r'{{if eq .nivel "info"}}{{printf "\033[1;34mINFO\033[0m   "}}'
    r'{{else if eq .nivel "aviso"}}{{printf "\033[1;33mAVISO\033[0m  "}}'
    r'{{else if eq .nivel "alto"}}{{printf "\033[1;31mALTO\033[0m   "}}'
    r'{{else if eq .nivel "critico"}}{{printf "\033[1;31mCRÍTICO\033[0m"}}'
    r'{{else if eq .nivel "error"}}{{printf "\033[1;31mERROR\033[0m  "}}'
    "{{else}}{{.nivel | upper}}{{end}}"
)
DETALLE = '{{.componente}} · {{.mensaje}}{{if ne .origen "-"}} · {{.origen}}{{end}}'
FORMATO = " | line_format `" + GRAVEDAD + " · " + DETALLE + "`"
LOKI = {"type": "loki", "uid": "homelab-loki"}


def registro(v, titulo, filtro):
    v.fila("Eventos · hasta 72 h")
    selector = '{aplicacion=~"caddy|rustdesk",servicio=~"' + filtro + '"}'
    # Conservar los avisos previos de interés en las vistas de resumen.
    expr = (
        selector
        + ' !~ "^(lectura_correcta|incremento_descartados)$"'
        + PATRON
        + " | line_format `"
        + GRAVEDAD
        + " · {{if .mensaje}}"
        + DETALLE
        + "{{else}}{{.servicio}} · {{__line__}}{{end}}`"
    )
    lista(
        v,
        titulo,
        expr,
        10,
        "RustDesk conserva el motivo y la hora cuando están disponibles. Caddy resume las incidencias de la ronda. Las señales rutinarias se omiten.",
    )


def lista(v, titulo, expr, alto, ayuda, limite=250):
    p = v.nuevo(5, titulo, 0, 24, alto, ayuda)
    p.pop("fieldConfig")
    p.update(
        type="logs",
        datasource=LOKI,
        targets=[dict(refId="A", datasource=LOKI, expr=expr, queryType="range", maxLines=limite)],
        options=dict(
            showTime=True,
            showLevel=False,
            showLabels=False,
            wrapLogMessage=True,
            sortOrder="Descending",
            enableLogDetails=True,
            dedupStrategy="none",
        ),
    )
    v.y += alto


def registro_rd(investigar=False, panel=None):
    v = Vista(
        "registro-rd",
        "Actividad de RustDesk y Nginx durante las últimas 72 h. El alias pertenece al origen observado, que puede ser un proxy compartido.",
        ["seguridad", "nginx", "logs"],
    )
    v.d["links"].insert(2, enlace("08 · RustDesk y RD Panel", "homelab-rustdesk"))
    v.d["time"] = {"from": "now-6h", "to": "now"}
    variables = []
    for nombre, etiqueta, indice in [
        ("componente", "Componente", 1),
        ("nivel", "Gravedad", 4),
        ("categoria", "Categoría", 2),
        ("resultado", "Resultado", 3),
    ]:
        valores = sorted({campos[indice] for campos in CATALOGO.values()})
        variables.append(
            dict(
                type="custom",
                name=nombre,
                label=etiqueta,
                query=",".join(valores),
                multi=False,
                includeAll=True,
                allValue=".*",
                current={"text": "Todos", "value": "$__all"},
            )
        )
    for k, t in (("origen", "Origen"), ("buscar", "Buscar")):
        variables.append(
            dict(type="textbox", name=k, label=t, query="", current={"text": "", "value": ""})
        )
    if investigar:
        variables[-2]["label"] = "IP o alias"
        variables.append(
            dict(
                type="textbox",
                name="pais",
                label="País",
                query="",
                current={"text": "", "value": ""},
            )
        )
        if panel:
            if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]+)?", panel):
                raise ValueError("Se requiere el origen HTTPS de RD Panel")
            for tab, titulo in [
                ("logins", "Usuarios · RD Panel"),
                ("admin", "Acciones · RD Panel"),
            ]:
                v.d["links"].append(
                    dict(
                        type="link",
                        title=titulo,
                        url=panel + "/audit?tab=" + tab,
                        targetBlank=True,
                        includeVars=False,
                        keepTime=False,
                        icon="external link",
                    )
                )
        v.d["description"] = (
            "Actividad de las últimas 72 h. IP observada y país estimado por IPtoASN. El origen puede ser un proxy compartido. La auditoría de usuarios requiere permisos de administración en RD Panel."
        )
    v.d["templating"]["list"] = variables
    fuente = "rd_actividad" if investigar else "rustdesk"
    # El orden distingue dos entradas del mismo milisegundo al aplicar line_format.
    patron = PATRON.replace("<_>", "<orden>")
    formato = FORMATO
    filtro = " | origen=~`.*${origen:regex}.*`"
    if investigar:
        patron = patron[:-1] + ' | ip=<ip> pais=<pais> motivo=<motivo> mensaje_original=<mensaje_original>"'
        filtro = (
            " | (origen=~`.*${origen:regex}.*` or ip=~`.*${origen:regex}.*`)"
            " | pais=~`(?i).*${pais:regex}.*`"
        )
        formato = (
            " | line_format `"
            + GRAVEDAD
            + ' · {{.componente}} · {{.mensaje}}{{if ne .ip "-"}} · {{.ip}}{{if ne .pais "-"}} ({{.pais}}){{end}}{{end}}'
            + '{{if ne .origen "-"}} · {{.origen}}{{end}}`'
        )
    expr = (
        '{aplicacion="'
        + fuente
        + ('",formato="original' if investigar else '')
        + '",nivel=~"$nivel"} |= "$buscar"'
        + patron
        + ' | componente=~"$componente" | categoria=~"$categoria" | resultado=~"$resultado"'
        + filtro
        + ' | mensaje!=""'
    )

    def total(criterio):
        return (
            "sum(count_over_time("
            + expr
            + criterio
            + " | keep nivel [${__range_s}s])) or vector(0)"
        )

    ayuda = "Registros del periodo seleccionado, incluidos los HTTP 401. Una misma operación puede generar varias entradas."
    v.indicadores(
        ("Eventos", total(""), "short", ayuda),
        (
            "Fallos · RD Panel",
            total(' | componente="Panel" | categoria="Acceso" | resultado=~"Rechazado|Limitado"'),
            "short",
            "Cada rechazo o límite en la auditoría de acceso cuenta una vez. Los estados HTTP se cuentan por separado.",
        ),
        (
            "Rechazos · hbbs",
            total(' | componente="hbbs" | resultado="Rechazado"'),
            "short",
            "Rechazos del servidor de identificación de RustDesk.",
        ),
        (
            "HTTP 401 · Nginx",
            total(' | componente="Nginx" | mensaje=~"HTTP 401 .*"'),
            "short",
            "Respuestas HTTP 401. Incluye consultas sin sesión y envíos de credenciales.",
        ),
        ("Administración", total(' | categoria="Administración"'), "short", ayuda),
        ("Alta o crítica", total(' | nivel=~"alto|critico"'), "short", ayuda),
    )
    for p in v.d["panels"][1:]:
        p["datasource"] = LOKI
        for t in p["targets"]:
            t.update(datasource=LOKI, queryType="instant")
    lista(
        v,
        "Actividad · últimas 250 entradas",
        expr + formato,
        15,
        "Despliega una línea y busca mensaje_original en los campos analizados. Muestra el fragmento técnico filtrado o los campos de auditoría disponibles. País aproximado según IPtoASN. LOCAL identifica una dirección privada. Las ráfagas resumen una IP por ronda. El desglose de respuestas 2xx se omite si hay ambigüedad entre orígenes. Una respuesta de API puede ser pública. «Posible escaneo» indica un patrón de peticiones, no un acceso confirmado. Los usuarios se consultan en RD Panel."
        if investigar
        else "Usa el alias de origen para relacionar eventos. Un proxy puede agrupar clientes.",
    )
    return v


def actividad(servicio, campos, ventana="5m"):
    """Incremento aproximado del contador en la ventana, incluso tras un reinicio."""
    return (
        'sum(increase(homelab_app_valor{servicio="'
        + servicio
        + '",campo=~"'
        + campos
        + '"}['
        + ventana
        + "]) and on(servicio) "
        + FRESCO
        + ")"
    )


def seguridad():
    v = Vista(
        "seguridad",
        "Accesos, auditoría y señales de RustDesk. Los contadores son agregados.",
        ["nginx", "registro-rd", "logs"],
    )
    v.d["links"].insert(2, enlace("08 · RustDesk y RD Panel", "homelab-rustdesk"))
    lectores = "rd_panel|rd_motor|rd_firewall|rd_admin"
    ayuda = "Incrementos estimados en ventanas de cinco minutos. Una visita al formulario de acceso no equivale a un intento."
    v.indicadores(
        ("Lectores de 4", "sum(" + activo(lectores) + ")", "short", AYUDA),
        (
            "Accesos · 1 h",
            actividad("rd_panel", "correctos", "1h"),
            "short",
            "Inicios de sesión correctos en RD Panel durante la última hora. Estimación.",
        ),
        (
            "Rechazos · 5 min",
            actividad("rd_panel", "fallos|limitados|tokens_fallidos"),
            "short",
            ayuda,
        ),
        (
            "Alarmas · 1 h",
            actividad("rd_panel", "alarmas", "1h"),
            "short",
            "Alarmas que los clientes registraron en el panel. Estimación.",
        ),
    )

    def panel(*items):
        return [(titulo, actividad("rd_panel", campo)) for titulo, campo in items]

    v.bloque(
        (
            "Autenticación · 5 min",
            panel(
                ("Correctos", "correctos"),
                ("Fallidos", "fallos"),
                ("Limitados", "limitados"),
                ("Tokens rechazados", "tokens_fallidos"),
            ),
            "short",
            ayuda,
        ),
        (
            "Auditoría · 5 min",
            panel(
                ("Conexiones", "conexiones"),
                ("Archivos", "transferencias"),
                ("Alarmas", "alarmas"),
                ("Rechazados", "rechazadas"),
                ("Errores", "errores"),
            ),
            "short",
            "Eventos declarados por los clientes a RD Panel. La cobertura depende de los clientes y de su configuración.",
        ),
    )
    v.fila("Tráfico nativo y perímetro")

    def por_minuto(campo):
        return "60 * " + suma("rd_firewall", campo, True)

    v.bloque(
        (
            "Paquetes de entrada",
            [(k.upper(), por_minuto(k)) for k in ("tcp", "udp")],
            "suffix: paq/min",
            "Media por minuto de los últimos cinco minutos. Solo paquetes nuevos de las reglas de RustDesk. Una sesión puede generar varios paquetes.",
        ),
        (
            "Descartes de nftables",
            [("Descartados", por_minuto("descartados"))],
            "suffix: paq/min",
            "Media por minuto de los últimos cinco minutos. Incluye tráfico ajeno a RustDesk. En 08d se registra el cambio de nivel por ronda. Aviso desde 15 paq/min y el triple de la media durante dos rondas, alto desde 50 y crítico desde 200.",
        ),
    )
    v.bloque(
        (
            "Avisos del motor · 5 min",
            [(k, actividad("rd_motor", k + "_avisos")) for k in ("hbbs", "hbbr", "panel")],
            "short",
            "Clasificación aproximada de avisos y errores del registro local. Se separan las sondas informativas. Panel agrupa las líneas sin identificación de hbbs o hbbr.",
        ),
        (
            "Registro del motor · 5 min",
            [
                ("Sondas de relay", actividad("rd_motor", "sondas")),
                ("Recortes", actividad("rd_motor", "truncado")),
            ],
            "short",
            "Un recorte indica que se ha superado el límite de tiempo o de líneas de la lectura.",
        ),
    )
    v.bloque(("Lecturas · 1 válida, 0 fallo", activo(lectores), "short"))
    v.fila("Auditoría administrativa")
    ultima = suma("rd_admin", "ultima")
    v.indicadores(
        (
            "Acciones · 24 h",
            suma("rd_admin", ".*_24h"),
            "short",
            "Acciones registradas en RD Panel durante las 24 horas anteriores a la lectura.",
        ),
        (
            "Desde la última acción",
            f"(time() - ({ultima} > 0)) or (({ultima} == 0) - 1)",
            "dtdurations",
            "Tiempo desde la última acción administrativa conservada. Se utiliza la hora registrada por RD Panel.",
        ),
        (
            "Registros conservados",
            suma("rd_admin", "acciones"),
            "short",
            "Total de la tabla de auditoría. Una limpieza del historial reduce esta cifra.",
        ),
    )
    v.d["panels"][-2]["options"]["text"]["valueSize"] = 18
    v.d["panels"][-2]["fieldConfig"]["defaults"]["mappings"] = [
        {"type": "value", "options": {"-1": {"text": "Sin acciones", "index": 0}}}
    ]

    def categorias(sufijo):
        return [(nombre, suma("rd_admin", k + sufijo)) for k, nombre in ADMIN.items()]

    v.bloque(
        (
            "Historial por categoría",
            categorias(""),
            "short",
            "Todas las acciones conservadas al cierre del periodo, sin identidades ni detalles del cambio.",
        ),
        (
            "Acciones por tipo · 24 h",
            categorias("_24h"),
            "short",
            "Cada punto cuenta las acciones en las 24 horas anteriores. Las bajas corresponden a usuarios eliminados. Contraseñas incluye cambios y restablecimientos.",
        ),
    )
    barras, tendencia = v.d["panels"][-2:]
    tendencia["fieldConfig"]["defaults"]["custom"]["axisSoftMax"] = 1
    tendencia["options"]["legend"]["height"] = 106
    barras["type"] = "bargauge"
    barras["fieldConfig"]["defaults"].pop("custom")
    barras["fieldConfig"]["defaults"]["unit"] = "none"
    barras["options"] = dict(
        orientation="horizontal",
        displayMode="gradient",
        showUnfilled=True,
        reduceOptions=dict(values=False, calcs=["lastNotNull"], fields=""),
    )
    for t in barras["targets"]:
        t.update(instant=True, range=False)
    v.fila("Eventos destacados · hasta 72 h")
    lista(
        v,
        "RustDesk · últimos 25 eventos",
        '{aplicacion="rustdesk",servicio=~"rd_.*"}'
        + PATRON
        + ' | mensaje!="" | nivel!="info" or categoria="Administración" or resultado="Recuperado"'
        + FORMATO,
        10,
        "En 08d puedes filtrar la actividad completa, incluidos los accesos correctos y el relay. Los antiguos resúmenes se conservan en 14.",
        limite=25,
    )
    # Conservar los enlaces directos de la primera versión de 08b.
    original = {12: 14, 14: 17, 15: 18, 16: 19, 17: 20, 18: 12, 19: 21, 20: 15, 21: 16}
    for p in v.d["panels"]:
        p["id"] = original.get(p["id"], p["id"])
    return v


def nginx():
    v = Vista(
        "nginx",
        "Nginx del LXC de RustDesk · web y API. El tráfico nativo se muestra en 08b.",
        ["seguridad", "registro-rd", "logs"],
    )
    v.d["links"].insert(2, enlace("08 · RustDesk y RD Panel", "homelab-rustdesk"))

    def tasa(k):
        return suma("nginx", k, True)

    def media(s, n):
        return tasa(s) + " / (" + tasa(n) + " > 0)"

    def recuento(campos):
        # Seis muestras delimitan cinco intervalos. Evitar extrapolaciones y huecos.
        m = f'homelab_app_valor{{servicio="nginx",campo=~"{campos}"}}'
        marca = 'homelab_app_timestamp_seconds{servicio="nginx"}'
        return (
            f"sum(({m} - {m} offset 5m)"
            f" and (count_over_time({m}[6m]) == 6) and (resets({m}[6m]) == 0)"
            f" and on(servicio) (changes({marca}[6m]) == 5)"
            f" and on(servicio) (abs({marca} - {marca} offset 5m - 300) <= 5)"
            f" and on(servicio) {FRESCO})"
        )

    ayuda = (
        "Diferencia entre los contadores de hace cinco rondas y los actuales, sin extrapolar. "
        "Se deja un hueco si faltan muestras, hay reinicios o la ventana está incompleta."
    )
    v.indicadores(
        ("Recogida", activo("nginx"), "short", AYUDA, ESTADO),
        ("Peticiones · 5 min", recuento("http|https"), "short", ayuda),
        ("401 y 403 · 5 min", recuento("no_autorizado|prohibido"), "short", ayuda),
        ("Errores 5xx · 5 min", recuento("c5"), "short", ayuda),
    )
    v.bloque(
        (
            "Web y API · 5 min",
            [(k.upper(), recuento(k)) for k in ("http", "https")],
            "short",
            ayuda,
        ),
        (
            "Respuestas · 5 min",
            [(f"{i}xx", recuento("c" + str(i))) for i in range(2, 6)],
            "short",
            ayuda,
        ),
    )
    v.bloque(
        (
            "Respuestas 2xx por tipo · 5 min",
            [
                (nombre, recuento("c2_" + tipo))
                for nombre, tipo in [
                    ("API", "api"),
                    ("HTML", "html"),
                    ("Estáticos", "estaticos"),
                    ("Otros", "otros"),
                ]
            ],
            "short",
            ayuda + " La ruta /api tiene prioridad. El resto se clasifica por el tipo de contenido de la respuesta. Otros incluye respuestas sin tipo conocido. Un 2xx de API puede corresponder a datos públicos. Consulta las ráfagas por origen en 08d.",
        ),
    )
    desglose = v.d["panels"][-1]
    v.bloque(
        (
            "Respuestas 4xx · 5 min",
            [
                (k, recuento(campo))
                for k, campo in [
                    ("401", "no_autorizado"),
                    ("403", "prohibido"),
                    ("404", "ausente"),
                    ("429", "limitado"),
                ]
            ],
            "short",
            ayuda + " Un código 404 también puede corresponder a una ruta inexistente. Los fallos de login se comprueban en 08b.",
        ),
        (
            "Tiempos medios",
            [
                ("Petición completa", media("duracion", "http|https")),
                ("Cabecera del backend", media("ttfb", "upstream")),
            ],
            "s",
            "Duración completa en Nginx y espera de cabecera solo en peticiones con tiempo del backend. Se dejan huecos si no hay tráfico.",
        ),
    )
    v.bloque(
        (
            "Tráfico web",
            [
                (k, "8 * " + tasa(campo))
                for k, campo in [("Entrada", "recibidos"), ("Salida", "enviados")]
            ],
            "bps",
            "Bytes de la petición y respuesta, incluidas las cabeceras, expresados en bits por segundo.",
        ),
        (
            "Integridad del registro",
            [("Recortes o descartes", recuento("truncado"))],
            "short",
            "Incidencias en los últimos cinco minutos por líneas incompletas, formato inesperado o rotación sin continuidad.",
        ),
    )
    registro(v, "Eventos de Nginx", "nginx")
    # Reservar el ID nuevo para el desglose y mantener los enlaces a los demás paneles.
    for panel in v.d["panels"]:
        if panel["id"] > desglose["id"]:
            panel["id"] -= 1
    desglose["id"] = len(v.d["panels"])
    return v


def generar(carpeta):
    for construir in (
        proxy,
        vpn,
        multimedia,
        gestion,
        descargas,
        aplicaciones,
        identidad,
        seguridad,
        nginx,
        registro_rd,
        logs,
    ):
        if construir is registro_rd:
            vista = registro_rd(
                os.environ.get("RD_INVESTIGAR") == "1", os.environ.get("RD_PANEL_URL")
            ).d
        else:
            vista = construir().d
        (carpeta / (vista["uid"].removeprefix("homelab-") + ".json")).write_text(
            json.dumps(vista, ensure_ascii=False, indent=2) + "\n"
        )
    for nombre, nuevos in [
        ("red", ["proxy", "vpn"]),
        ("rustdesk", ["seguridad", "nginx", "registro-rd", "logs"]),
    ]:
        path = carpeta / (nombre + ".json")
        if path.exists():
            vista = json.loads(path.read_bytes())
            for k in nuevos:
                if link(k) not in vista["links"]:
                    vista["links"].append(link(k))
            path.write_text(json.dumps(vista, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    generar(Path(sys.argv[1]))
