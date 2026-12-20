"""Contrato cerrado de agregados por emisor. Ninguna etiqueta procede del tráfico."""

import math
import os

PROXY = "proxmox authentik requiem jellyfin seerr vaultwarden immich overleaf grafana kuma adicional rdpanel".split()
CORTES = ("0.005", "0.01", "0.025", "0.05", "0.1", "0.25", "0.5", "1", "2.5", "5", "10", "+Inf")
HTTP = "c2 c3 c4 c5 errores segundos entrada salida primero respuestas".split()
VPN = "activo conocidos online anunciadas aprobadas avisos entrada salida entrada_directa salida_directa entrada_derp salida_derp entrada_relay salida_relay descartados".split()
IDENTIDAD = "workers cola logins fallos segundos peticiones conexiones bytes".split()
APPS = {
    "jellyfin": "peliculas episodios",
    "navidrome": "pistas albumes artistas",
    "requiem": "",
    "aurral": "",
    "flaresolverr": "",
    "immich": "elementos conexiones bytes",
    "overleaf": "",
    "vaultwarden": "adjuntos",
    "seerr": "pending processing available declined total",
    "radarr": "cola errores avisos pendientes salud",
    "sonarr": "cola errores avisos pendientes salud",
    "prowlarr": "salud indexadores",
    "bazarr": "series peliculas",
    "qbittorrent": "api guardados",
    "redis_immich": "clientes memoria comandos",
    "redis_overleaf": "clientes memoria comandos",
    "mongo": "clientes memoria operaciones",
    "gluetun": "activo compartida",
}
CADDY = (
    [f"b{i}" for i in range(len(CORTES))]
    + [f"t{i}" for i in range(len(CORTES))]
    + "normal_n normal_s cambio_n cambio_s parcial_n parcial_s".split()
)
ADMIN = {
    "ajustes": "Configuración",
    "bajas": "Bajas de usuario",
    "claves": "Contraseñas",
    "usuarios": "Usuarios/grupos",
    "dispositivos": "Dispositivos",
    "agenda": "Agenda",
    "comandos": "Comandos",
    "otros": "Otros",
}
SEGURIDAD = {
    "rd_panel": "correctos fallos limitados tokens_fallidos auditorias rechazadas errores conexiones transferencias alarmas".split(),
    "rd_motor": "hbbs_avisos hbbr_avisos panel_avisos sondas truncado".split(),
    "rd_admin": ["acciones", "ultima", *ADMIN, *(k + "_24h" for k in ADMIN)],
    "rd_firewall": "tcp udp web tls descartados".split(),
    "nginx": "http https c2 c3 c4 c5 no_autorizado prohibido ausente limitado enviados recibidos duracion upstream ttfb truncado".split(),
}
# El receptor acepta también el lote anterior completo durante el despliegue.
TIPOS_2XX = ("api", "html", "estaticos", "otros")
CAMPOS_2XX = ["c2_" + tipo for tipo in TIPOS_2XX]
CONTRATO = {
    "rustdesk": SEGURIDAD,
    "caddy": {**{"http_" + k: HTTP for k in PROXY}, "caddy": CADDY},
    "vpn": {"tailscale": VPN},
    "authentik": {"identidad": IDENTIDAD},
    "apps": {k: ["segundos"] + v.split() for k, v in APPS.items()},
}


def render(motor, datos, fecha):
    contrato = CONTRATO[motor]
    if not isinstance(datos, dict) or datos.keys() != contrato.keys():
        raise ValueError()
    lineas = []
    for servicio, claves in contrato.items():
        fila = datos[servicio]
        etiqueta = f'servicio="{servicio}"'
        lineas.extend(
            [
                f"homelab_app_success{{{etiqueta}}} {int(fila is not None)}",
                f"homelab_app_timestamp_seconds{{{etiqueta}}} {fecha}",
            ]
        )
        if fila is None:
            continue
        if servicio == "nginx" and isinstance(fila, dict) and "c2_api" in fila:
            claves = claves + CAMPOS_2XX
        if not isinstance(fila, dict) or set(fila) != set(claves):
            raise ValueError()
        for i, k in enumerate(claves):
            n = fila[k]
            if type(n) not in (float, int) or not 0 <= n < 2**53 or not math.isfinite(n):
                raise ValueError()
            if servicio == "caddy" and k[1:].isdigit():
                tipo = "ttfb" if k[0] == "t" else "http"
                lineas.append(
                    f'homelab_app_{tipo}_seconds_bucket{{{etiqueta},le="{CORTES[int(k[1:])]}"}} {n}'
                )
            else:
                lineas.append(f'homelab_app_valor{{{etiqueta},campo="{k}"}} {n}')
    return "\n".join(lineas) + "\n"


NIVELES = {
    "rd_panel": {
        "correctos": "info",
        "fallos": "aviso",
        "limitados": "aviso",
        "tokens_fallidos": "aviso",
        "rechazadas": "aviso",
        "errores": "error",
        "conexiones": "info",
        "transferencias": "info",
        "alarmas": "aviso",
    },
    "rd_motor": {
        "hbbs_avisos": "aviso",
        "hbbr_avisos": "aviso",
        "panel_avisos": "aviso",
        "truncado": "error",
    },
    "rd_admin": {k: "aviso" if k in ("bajas", "claves") else "info" for k in ADMIN},
    "rd_firewall": {},
    "nginx": {
        "no_autorizado": "aviso",
        "prohibido": "aviso",
        "ausente": "info",
        "limitado": "aviso",
        "c5": "error",
        "truncado": "error",
    },
}


def eventos(base, datos, fecha, fuente="proxy"):
    """Solo estados del lector y variaciones de contadores. Sin mensajes originales."""
    carpeta = base / "eventos"
    if not carpeta.is_dir():
        return
    import json

    estado = base / "estado" / ("proxy.json" if fuente == "proxy" else "eventos-rustdesk.json")
    previo = json.loads(estado.read_bytes()) if estado.exists() else {}
    lineas = []
    for k, fila in datos.items():
        antes = previo.get(k)
        if fila is None:
            if k not in previo or antes is not None:
                lineas.append(f"{k} error fallo_lectura")
        elif antes is None:
            if k in previo:
                lineas.append(f"{k} info lectura_recuperada")
        elif k in NIVELES:
            for campo, nivel in NIVELES[k].items():
                # Una categoría nueva establece su referencia sin reproducir el histórico.
                if campo in antes and fila[campo] > antes[campo]:
                    lineas.append(f"{k} {nivel} incremento_{campo}")
        elif k != "caddy":
            for campo, nivel in [("c4", "aviso"), ("c5", "error"), ("errores", "error")]:
                if fila[campo] - antes[campo] >= (10 if campo == "c4" else 1):
                    lineas.append(f"{k} {nivel} incremento_{campo}")
    if lineas:
        archivo = carpeta / (fuente + ".log")
        if archivo.exists() and archivo.stat().st_size >= 524288:
            os.replace(archivo, carpeta / (fuente + ".anterior"))
        with archivo.open("a") as f:
            os.fchmod(f.fileno(), 0o640)
            f.writelines(f"{fecha} {l}\n" for l in lineas)
    tmp = estado.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(datos, t=fecha)))
    os.replace(tmp, estado)
