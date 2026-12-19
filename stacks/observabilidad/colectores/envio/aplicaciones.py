"""Contrato cerrado de agregados por emisor. Ninguna etiqueta procede del tráfico."""

import math
import os

PROXY = "proxmox authentik requiem jellyfin seerr vaultwarden immich overleaf grafana kuma adicional rdpanel".split()
CORTES = ("0.005", "0.01", "0.025", "0.05", "0.1", "0.25", "0.5", "1", "2.5", "5", "10", "+Inf")
HTTP = "c2 c3 c4 c5 errores segundos entrada salida".split()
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
CONTRATO = {
    "caddy": {**{"http_" + k: HTTP for k in PROXY}, "caddy": ["b" + str(i) for i in range(len(CORTES))]},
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
        if not isinstance(fila, dict) or set(fila) != set(claves):
            raise ValueError()
        for i, k in enumerate(claves):
            n = fila[k]
            if type(n) not in (float, int) or not 0 <= n < 2**53 or not math.isfinite(n):
                raise ValueError()
            if servicio == "caddy":
                lineas.append(f'homelab_app_http_seconds_bucket{{{etiqueta},le="{CORTES[i]}"}} {n}')
            else:
                lineas.append(f'homelab_app_valor{{{etiqueta},campo="{k}"}} {n}')
    return "\n".join(lineas) + "\n"


def eventos(base, datos, fecha):
    """Solo estados del lector y variaciones de contadores. Sin mensajes originales."""
    carpeta = base / "eventos"
    if not carpeta.is_dir():
        return
    import json

    estado = base / "estado" / "proxy.json"
    previo = json.loads(estado.read_bytes()) if estado.exists() else {}
    lineas = []
    for k, fila in datos.items():
        antes = previo.get(k)
        if fila is None:
            if k not in previo or antes is not None:
                lineas.append(f"{k} error fallo_lectura")
        elif antes is None:
            lineas.append(f"{k} info lectura_correcta")
        elif k == "caddy":
            if fecha // 900 != int(previo.get("t", 0)) // 900:
                lineas.append("caddy info lectura_correcta")
        else:
            for campo, nivel in [("c4", "aviso"), ("c5", "error"), ("errores", "error")]:
                if fila[campo] > antes[campo]:
                    lineas.append(f"{k} {nivel} incremento_{campo}")
    if lineas:
        archivo = carpeta / "proxy.log"
        if archivo.exists() and archivo.stat().st_size >= 524288:
            os.replace(archivo, carpeta / "proxy.anterior")
        with archivo.open("a") as f:
            os.fchmod(f.fileno(), 0o640)
            f.writelines(f"{fecha} {l}\n" for l in lineas)
    tmp = estado.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(datos, t=fecha)))
    os.replace(tmp, estado)
