"""Datos sintéticos de los dos colectores opcionales para el laboratorio."""
import math
import os


def emitir(t, edad, escenario, valor):
    if edad > 8 * 3600 or edad % 60:
        return
    caida = escenario == "caida" and edad <= 900
    carga = escenario == "carga" and edad <= 900
    instante = t + edad - math.ceil(edad / 900) * 900
    disco = 'disco="principal",job="node",host="proxmox",instance="pve.example.org:9100"'
    for nombre, dato in {
        "timestamp_seconds": instante, "success": 1, "healthy": int(not carga),
        "percentage_used": 106 if carga else 18, "available_spare_percent": 4 if carga else 98,
        "critical_warning": int(carga), "media_errors_total": 3 if carga else 0,
        "temperature_celsius": 86 if carga else round(42 + 4 * math.sin(instante / 1700)),
        "capacity_bytes": 1000204886016
    }.items():
        valor("homelab_nvme_" + nombre, disco, dato)

    motores = [
        ("aplicaciones", 'job="node",host="debian",instance="vm.example.org:9100"',
         [("multimedia", "video"), ("multimedia", "series"), ("musica", "audio")]),
        ("identidad", 'job="motores-lxc",instance="motor.example.org:9100"',
         [("acceso", "directorio"), ("acceso", "datos")])
    ]
    fase = os.environ.get("FASE_DOCKER") == "1"
    if fase:
        canal = 'job="docker-local",instance="docker-local"'
        valor("up", canal, 1)
        valor("node_textfile_scrape_error", canal, 0)
        nombre, _, replicas = motores[1]
        motores[1] = (nombre, canal, replicas)
        motores[0][2].extend([("fotos", "web"), ("fotos", "datos"), ("editor", "cache")])
        for motor, proyecto, servicios in (
            ('metricas', 'observacion', ['paneles', 'series', 'sondas']),
            ('remoto', 'escritorio', ['panel']),
            ('datos', 'desarrollo', ['motor']),
        ):
            etiquetas = f'job="motores-lxc",instance="{motor}.example.org:9100"'
            if motor in ("metricas", "remoto"):
                etiquetas = canal
            motores.append((motor, etiquetas, [(proyecto, servicio) for servicio in servicios]))
    for j, (motor, origen, servicios) in enumerate(motores):
        base = f'{origen},motor="{motor}"'
        fallo = caida and motor == "identidad"
        valor("homelab_docker_timestamp_seconds", base, t)
        valor("homelab_docker_success", base, int(not fallo))
        if fallo:
            continue
        alarma = caida or 7200 <= edad < 7800
        if not fase:
            j = 0
        extra = int(j < 2)
        for nombre, dato in {
            "containers": len(servicios) + extra, "running": len(servicios), "exited": extra,
            "created": 0, "paused": 0, "dead": 0, "restarting": 0, "removing": 0,
            "unmapped": extra, "healthy": len(servicios) - int(alarma),
            "unhealthy": int(alarma), "starting": 0, "unchecked": 0,
        }.items():
            valor("homelab_docker_" + nombre, base, dato)
        for i, (proyecto, servicio) in enumerate(servicios):
            etiquetas = base + f',proyecto="{proyecto}",servicio="{servicio}"'
            s = 9 * 3600 - edad
            # Contadores crecientes con actividad variable por servicio.
            cpu = (1 + j / 3) * (s + 170 * math.sin(s / 240 + i)) / (4 + 3*i)
            red = (s + 430 * math.cos(s / 590 + i)) * 1050000 / (1 + i)
            io = (s + 350 * math.cos(s / 430 + i)) * 3900000 / (1 + i)
            for nombre, dato in {
                "state": 1, "health": int(not (alarma and i == 0)), "stats_success": 1,
                "memory_limit_bytes": 2**31, "cpu_limit_cores": 2,
                "restarts_total": int(i == 0 and edad < (600 if escenario == "reinicio" else 7200)),
                "recreations_total": int(i == 1 and edad < 12600),
                "cpu_seconds_total": cpu, "memory_bytes": (1.2 + .12 * math.sin(s / 850 + i)) * 2**30 * (1+j/6) / (1+i),
                "read_bytes_total": io, "written_bytes_total": int(red * .6),
                "receive_bytes_total": red, "transmit_bytes_total": int(io * .55)
            }.items():
                if j and nombre in ('read_bytes_total','written_bytes_total'):
                    continue
                valor("homelab_docker_" + nombre, etiquetas, dato)
