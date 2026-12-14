"""Sólo laboratorio. Contrato sintético del adaptador textfile cada minuto."""
import math


def servicios(valor, contador, t, s, ciclo, pulso, carga, caida):
    datos = {
        "caddy": {"http_2xx_total": 3 + ciclo * 4, "http_4xx_total": 0.1 * pulso,
                  "http_5xx_total": 1.5 if carga else 0.025 * pulso},
        "authentik": {"queued_tasks": int(ciclo * 3)},
        "authentik-eventos": {"login_events": int(38 + 4 * math.sin(s / 4000)),
                              "login_failed_events": 3 + int(ciclo * 2)},
        "pihole": {"dns_queries": 8500 + int(ciclo * 500), "dns_blocked": 1400 + int(ciclo * 160)},
        "tailscale": {"inbound_bytes_total": 1e5 + pulso * 2e6, "outbound_bytes_total": 8e5 * ciclo},
        "jellyfin": {"playing_sessions": 1 + int(ciclo * 3), "transcoding_sessions": int(ciclo > .6)},
        "immich": {"jobs_waiting": int(6 * pulso), "jobs_active": int(ciclo * 5), "jobs_failed": int(carga)},
        "navidrome": {"library_album": 265 + int(s / 3600)},
        "radarr": {"queue_items": int(ciclo * 6)},
        "sonarr": {"queue_items": 3 + int(pulso * 4)},
        "seerr": {"pending_requests": 2 + int(ciclo * 2)},
        "qbittorrent": {"download_bytes_per_second": 2e6 * (ciclo + pulso), "upload_bytes_per_second": 3e5 * ciclo},
        "postgresql": {"sessions": 3 + int(ciclo * 11)},
        "mongodb": {"clients": 6 + int(pulso * 6)},
        "redis": {"used_memory_bytes": int(1e6 * (44 + 5 * ciclo))},
        "valkey": {"used_memory_bytes": int(1e6 * (90 + 8 * pulso))},
    }
    for servicio, muestras in datos.items():
        labels = f'job="node",host="debian",instance="vm.example.org:9100",servicio="{servicio}"'
        fallo = servicio == "immich" and (caida or 7200 <= s % 14400 < 7500)
        valor("homelab_app_read_success", labels, int(not fallo))
        valor("homelab_app_read_timestamp_seconds", labels, t)
        if fallo:
            continue
        for nombre, dato in muestras.items():
            if nombre.endswith("_total"):
                contador("homelab_app_" + nombre, labels, dato, 60)
            else:
                valor("homelab_app_" + nombre, labels, dato)
