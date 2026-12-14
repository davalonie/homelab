"""Entrada estándar local → métricas permitidas para textfile. No abre conexiones."""
import argparse
from collections import defaultdict
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time


LIMITE = 4 * 1024 * 1024
# Los nombres de campos y las etiquetas salen del código, nunca de la aplicación.
CAMPOS = {
    "postgresql": {"sessions": "sessions", "commits": "commits_total",
                   "rollbacks": "rollbacks_total", "deadlocks": "deadlocks_total",
                   "size_bytes": "database_size_bytes"},
    "mongodb": {"clients": "clients", "available": "available_connections", "queries": "queries_total",
                "inserts": "inserts_total", "updates": "updates_total", "primary": "writable_primary"},
    "redis": {"connected_clients": "clients", "blocked_clients": "blocked_clients",
              "used_memory": "used_memory_bytes", "evicted_keys": "evicted_keys_total",
              "total_commands_processed": "commands_total"},
    "pihole": {"total": "dns_queries", "blocked": "dns_blocked", "cached": "dns_cached",
               "forwarded": "dns_forwarded"},
    "radarr": {"totalCount": "queue_items", "errors": "queue_has_errors", "warnings": "queue_has_warnings"},
    "seerr": {"pending": "pending_requests", "processing": "processing_requests"},
    "qbittorrent": {"dl_info_speed": "download_bytes_per_second", "up_info_speed": "upload_bytes_per_second"},
}
CAMPOS["sonarr"] = CAMPOS["radarr"]
CAMPOS["valkey"] = CAMPOS["redis"]
NATIVOS = {
    "navidrome": {},
    "caddy": {"caddy_config_last_reload_successful": "reload_success",
              "caddy_reverse_proxy_upstreams_healthy": "healthy_upstreams"},
    "authentik": {"authentik_tasks_queued": "queued_tasks"},
    "tailscale": {"tailscaled_inbound_bytes_total": "inbound_bytes_total",
                  "tailscaled_outbound_bytes_total": "outbound_bytes_total",
                  "tailscaled_outbound_dropped_packets_total": "dropped_packets_total"},
}
SERVICIOS = sorted([*CAMPOS, *NATIVOS, "authentik-eventos", "immich", "jellyfin"])


def entero(dato):
    if type(dato) is not int or not 0 <= dato < 2**53:
        raise ValueError
    return dato


def bandera(dato):
    if type(dato) is not bool:
        raise ValueError
    return int(dato)


def nativos(servicio, contenido):
    from prometheus_client.parser import text_string_to_metric_families
    familias = NATIVOS[servicio]
    resultado = defaultdict(float)
    for familia in text_string_to_metric_families(contenido):
        for muestra in familia.samples:
            if muestra.name in familias:
                destino = familias[muestra.name]
            elif servicio == "navidrome" and muestra.name == "db_model_totals":
                modelo = muestra.labels.get("model")
                if modelo not in ("media", "album"):
                    continue
                destino = "library_" + modelo
            elif servicio == "navidrome" and muestra.name == "media_scan_last":
                estado = muestra.labels.get("success")
                if estado not in ("true", "false"):
                    continue
                destino = "scan_success_timestamp_seconds" if estado == "true" else "scan_failure_timestamp_seconds"
            elif servicio == "caddy" and muestra.name == "caddy_http_request_duration_seconds_count":
                codigo = muestra.labels.get("code", "")
                if not (len(codigo) == 3 and codigo.isdigit() and codigo[0] in "2345"):
                    continue
                destino = f"http_{codigo[0]}xx_total"
            else:
                continue
            if not math.isfinite(muestra.value) or muestra.value < 0:
                raise ValueError
            # Una marca de tiempo o un único estado nunca se suman entre instancias.
            if destino in resultado and (servicio == "navidrome" or destino == "reload_success"):
                raise ValueError
            if destino == "reload_success" and muestra.value not in (0, 1):
                raise ValueError
            resultado[destino] += muestra.value
            if not math.isfinite(resultado[destino]):
                raise ValueError
    if not resultado:
        raise ValueError
    return resultado


def convertir(servicio, contenido):
    if servicio in NATIVOS:
        return nativos(servicio, contenido)
    if servicio in ("redis", "valkey"):
        datos = {}
        for linea in contenido.splitlines():
            clave, _, valor = linea.partition(":")
            if clave in CAMPOS[servicio]:
                if clave in datos:
                    raise ValueError
                datos[clave] = int(valor)
    else:
        datos = json.loads(contenido)
    if servicio == "pihole":
        datos = datos["queries"]
    if servicio in CAMPOS:
        return {alias: (bandera if campo in ("primary", "errors", "warnings") else entero)(datos[campo])
                for campo, alias in CAMPOS[servicio].items()}
    if not isinstance(datos, list) or not all(isinstance(d, dict) for d in datos):
        raise ValueError
    if servicio == "immich" and datos:
        return {"jobs_" + campo: sum(entero(cola["statistics"][campo]) for cola in datos)
                for campo in ("waiting", "active", "failed", "delayed")}
    if servicio == "authentik-eventos":
        # No inferir cero de una respuesta sin eventos visibles para esa cuenta.
        observados = defaultdict(int)
        for evento in datos:
            if evento["action"] in ("login", "login_failed"):
                observados[evento["action"] + "_events"] += entero(evento["count"])
        if observados:
            return observados
    if servicio == "jellyfin":
        if any(s.get("NowPlayingItem") is not None and not isinstance(s["NowPlayingItem"], dict) for s in datos):
            raise ValueError
        reproducciones = [s["PlayState"] for s in datos if isinstance(s.get("NowPlayingItem"), dict)
                          and not bandera(s["PlayState"]["IsPaused"])]
        resultado = {"playing_sessions": len(reproducciones)}
        if all(r.get("PlayMethod") in ("DirectPlay", "DirectStream", "Transcode") for r in reproducciones):
            resultado["transcoding_sessions"] = sum(r["PlayMethod"] == "Transcode" for r in reproducciones)
        return resultado
    raise ValueError


def exponer(servicio, datos, instante):
    if servicio not in SERVICIOS:
        raise ValueError
    valores = {"read_success": int(bool(datos)), "read_timestamp_seconds": instante, **datos}
    lineas = []
    for campo, valor in sorted(valores.items()):
        nombre = "homelab_app_" + campo
        tipo = "counter" if campo.endswith("_total") else "gauge"
        lineas.extend((f"# HELP {nombre} Indicador agregado de aplicación ({campo}).",
                       f"# TYPE {nombre} {tipo}", f'{nombre}{{servicio="{servicio}"}} {valor}'))
    return "\n".join(lineas) + "\n"


def guardar(directorio, servicio, texto):
    if servicio not in SERVICIOS:
        raise ValueError
    with tempfile.NamedTemporaryFile(mode="w", dir=directorio, delete=False) as f:
        temporal = Path(f.name)
        try:
            f.write(texto)
            f.flush()
            temporal.chmod(0o640)
            temporal.replace(directorio / f"app-{servicio}.prom")
        finally:
            temporal.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("servicio", choices=SERVICIOS)
    parser.add_argument("--directorio", type=Path, help="Directorio textfile de Node Exporter")
    args = parser.parse_args()
    entrada = sys.stdin.buffer.read(LIMITE + 1)
    try:
        if len(entrada) > LIMITE:
            raise ValueError
        datos = convertir(args.servicio, entrada.decode("utf-8"))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError, ImportError):
        datos = {}
    texto = exponer(args.servicio, datos, int(time.time()))
    if args.directorio:
        guardar(args.directorio, args.servicio, texto)
    else:
        sys.stdout.write(texto)
    if not datos:
        sys.exit("Sin indicadores válidos. Comprueba el productor y el formato de la fuente.")


if __name__ == "__main__":
    main()
