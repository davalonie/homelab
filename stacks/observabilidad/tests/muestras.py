#!/usr/bin/env python3
"""Genera datos sintéticos OpenMetrics para un Prometheus de pruebas vacío.

python3 tests/muestras.py --fin 1762603200 > datos.om
promtool tsdb create-blocks-from openmetrics --max-block-duration=8d datos.om tsdb

Elige el mismo instante final en Grafana. Nunca importar en la TSDB real.
"""
import argparse
import math
import os
import sys
import time
from collections import defaultdict

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from colectores.muestras import emitir
from propuestas.muestras_servicios import servicios

GIB = 1024**3
HORA = 3600
DIA = 24 * HORA


def generar(fin, escenario):
    acumulados = defaultdict(float)
    sql_local = os.getenv("SQL_LOCAL") == "1"
    dns_local = os.getenv("DNS_LOCAL") == "1"
    corte = int(os.getenv("RD_CORTE") or 0) if os.getenv("RDPANEL") == "1" else 0
    canal = 'job="docker-local",instance="docker-local"'
    ampliar_kuma = os.environ.get("KUMA") == "1"
    sondas = ("Jellyfin", "Immich", "SQL Server", "RD Panel")
    if ampliar_kuma:
        sondas += ("Correo", "Caddy", "Calendario", "Agenda", "Biblioteca", "Notas", "Blog",
                   "Fotos", "Portal", "Radio", "Demo", "Imagen", "Pruebas", "Consola")

    def valor(nombre, etiquetas, dato):
        if corte and nombre.startswith(("homelab_rdpanel_", "rdpanel_")):
            if t >= corte - 300:
                # Mantener ambas fuentes durante cinco minutos con cifras distinguibles.
                nueva = "homelab_docker_" + nombre.removeprefix("homelab_")
                if nombre == "rdpanel_presence_known_devices":
                    dato_nuevo = 17
                elif nombre == "homelab_rdpanel_timestamp_seconds" and edad == 600:
                    dato_nuevo = t - 151
                else:
                    dato_nuevo = dato
                valor(nueva, canal, dato_nuevo)
            if t >= corte + 300:
                return
        if sql_local and nombre.startswith("homelab_mssql_"):
            nombre = nombre.replace("homelab_mssql_", "homelab_docker_mssql_")
        sys.stdout.write(f"{nombre}{{{etiquetas}}} {dato:.6f} {t}\n")

    def contador(nombre, etiquetas, tasa, intervalo=15):
        clave = nombre, etiquetas
        acumulados[clave] += tasa * intervalo
        valor(nombre, etiquetas, acumulados[clave])

    inicio = fin - (HORA if escenario == "corto" else 8 * DIA)
    for t in range(inicio, fin + 1, 15):
        edad = fin - t
        s = t - inicio
        carga = escenario == "carga" and edad <= 15 * 60
        caida = escenario == "caida" and edad <= 15 * 60
        hueco = escenario == "hueco" and 10 * 60 < edad <= 30 * 60

        if not hueco and edad <= 8 * HORA:
            emitir(t, edad, escenario, valor)

        # Una tarea periódica de fondo y otra ráfaga corta cada media hora.
        ciclo = (1 + math.sin(s / 1120)) / 2
        pulso = max(0, math.cos(s / 303)) ** 16
        actividad = 0.975 if carga else 0.08 + 0.12 * ciclo + 0.31 * pulso + 0.025 * math.sin(s / 39)
        if hueco:
            continue

        nodo = 'job="node",host="proxmox",instance="pve.example.org:9100"'
        rapl = nodo + ',path="/sys/class/powercap/intel-rapl:0'
        potencia = 5 + actividad * 32 + (24 if s % 3600 == 1500 else 0)
        contador("node_rapl_package_joules_total", rapl + '"', potencia)
        if escenario != "sin-dram":
            contador("node_rapl_dram_joules_total", rapl + ':2"', 1.5 + 2 * actividad)

        if edad % 60 == 0:
            pve = 'job="pve",instance="pve.example.org"'
            valor("up", pve, 1)
            valor("scrape_duration_seconds", pve, 0.18 + 0.12 * ciclo)
            valor("scrape_samples_post_metric_relabeling", pve, 175)
            almacen = pve + ',id="storage/nodo/local-lvm"'
            valor("pve_disk_size_bytes", almacen, 380 * GIB)
            valor("pve_disk_usage_bytes", almacen, (374 if carga else 178 + s / DIA) * GIB)
            for i, (nombre, cpu, ram) in enumerate((
                ("docker", 8, 16), ("proxy", 2, .5), ("identidad", 3, 3),
                ("metricas", 2, 2), ("dns", 1, 1), ("sql", 4, 4)
            )):
                tipo = "lxc" if i else "qemu"
                guest = pve + f',id="{tipo}/{900 + i}"'
                valor("pve_guest_info", guest + f',type="{tipo}",name="{nombre}",template="0"', 1)
                # Parada de DNS durante seis minutos hace unas tres horas.
                parado = i == 4 and (3 * HORA <= edad < 3 * HORA + 360 or caida)
                uptime = 3 * HORA - edad if i == 4 and edad < 3 * HORA else s + 3 * DIA
                valor("pve_up", guest, int(not parado))
                valor("pve_uptime_seconds", guest, 0 if parado else uptime)
                valor("pve_cpu_usage_limit", guest, cpu)
                valor("pve_memory_size_bytes", guest, ram * GIB)
                valor("pve_disk_size_bytes", guest, (160 if not i else 24) * GIB)
                if parado:
                    continue
                escala = 1 / (i + 1)
                valor("pve_cpu_usage_ratio", guest, actividad * escala + .015 * (1 + math.sin(s / 110 + i)))
                valor("pve_memory_usage_bytes", guest, 44.4 * 1024**2 if nombre=="proxy" else (.4 + .05 * i + .03 * math.sin(s / 940 + i)) * ram * GIB)
                valor("pve_disk_usage_bytes", guest, (5 + i + s / (8 * DIA)) * GIB if i else 0)
                for nombre, tasa in (("network_receive", 9e6), ("network_transmit", 4e6),
                                     ("disk_read", 6e6), ("disk_written", 2e6)):
                    contador(f"pve_{nombre}_bytes_total", guest, tasa * actividad * escala, 60)

        if edad > 8 * HORA:
            for host, instance, total, fraccion in (
                ("proxmox","pve",90,.48), ("debian","vm",150,.26)
            ):
                fs = (f'job="node",host="{host}",instance="{instance}.example.org:9100",'
                      'mountpoint="/",device="/dev/root",fstype="ext4"')
                valor("node_filesystem_avail_bytes", fs, (fraccion + (edad-8*HORA)/(80*DIA))*total*GIB)
            continue

        if edad % 60 == 0:
            for i, servicio in enumerate(("pve", "immich", "media")):
                copia = nodo + f',servicio="{servicio}"'
                intento = t - (s + i * 3600) % DIA
                fallo = i == 2 and caida
                for nombre, dato in {
                    "report_timestamp_seconds": t - s % 3600,
                    "schedule_enabled": int(not fallo),
                    "verified_success": int(not fallo),
                    "attempt_timestamp_seconds": intento,
                    "success_timestamp_seconds": intento - DIA * int(fallo),
                    "restore_test_timestamp_seconds": intento - DIA * (i+1),
                    "retention_seconds": DIA * (i+1)*7,
                    "size_bytes": (i+1) * 2.4 * GIB, "duration_seconds": 200*(i+1)
                }.items():
                    valor("homelab_backup_"+nombre, copia, dato)
            panel = 'job="rustdesk-panel",instance="panel.example.org:21114"'
            sesiones = 0 if caida else int(3 * ciclo + pulso)
            if os.environ.get("RDPANEL") == "1":
                panel = nodo
                valor("homelab_rdpanel_success", panel, int(not caida))
                valor("homelab_rdpanel_timestamp_seconds", panel, t)
            else:
                valor("up", panel, 1)
            valor("rdpanel_hbbs_up", panel, int(not caida))
            valor("rdpanel_hbbr_usage_up", panel, int(not caida))
            valor("rdpanel_presence_known_devices", panel, 14)
            valor("rdpanel_presence_online_devices", panel, 0 if caida else 4 + int(ciclo * 5))
            valor("rdpanel_hbbr_relay_sessions", panel, sesiones)
            valor("rdpanel_hbbr_relay_active_bytes", panel, sesiones * (1 + s % 1500) * 78000)
            valor("rdpanel_hbbr_relay_bandwidth_bits_per_second", panel, sesiones * actividad * 4e6)
            valor("rdpanel_hbbs_poll_errors_total", panel, int(caida))
            valor("rdpanel_hbbr_usage_errors_total", panel, int(caida))

            kuma = 'job="kuma",instance="kuma.example.org:3001"'
            sin_fuente = ampliar_kuma and 180 * 60 < edad <= 220 * 60
            valor("up", kuma, int(not sin_fuente))
            for i, servicio in enumerate(sondas, 1):
                if sin_fuente or (i == 5 and edad < 40 * 60):
                    continue
                monitor = kuma + f',servicio="{servicio}"'
                if not ampliar_kuma:
                    monitor += f',monitor_id="{i}"'
                fallo = (i == 2 and 135 * 60 < edad <= 145 * 60) or (i == 4 and caida)
                estado = int(not fallo)
                if i == 6 and edad <= 30 * 60:
                    estado = 2
                if i == 7 and edad <= 110 * 60:
                    estado = 3
                valor("monitor_status", monitor, estado)
                if not fallo:
                    valor("monitor_response_time", monitor, 6 * i + 12 * ciclo + 50 * pulso)
                    if i in (1, 2):
                        valor("monitor_cert_days_remaining", monitor, 66 if i == 1 else 12)
                        valor("monitor_cert_is_valid", monitor, 1)

            servicios(valor, contador, t, s, ciclo, pulso, carga, caida)
            if (dns_local or corte) and os.getenv("FASE_DOCKER") != "1" and not sql_local:
                valor("up", canal, 1)
            if dns_local:
                dns = canal + ',servicio="pihole"'
                valor("homelab_pihole_timestamp_seconds", dns, t - (155 if 900 < edad < 1200 else 5))
                valor("homelab_pihole_success", dns, int(not caida))
                for k, v in {
                    "queries": 80000 + int(ciclo * 9000), "blocked": 10000 + int(750 * pulso),
                    "cached": 64000 + int(ciclo * 6200), "forwarded": 4500 + int(ciclo * 1200),
                    "queries_per_second": 0.6 + 6 * actividad, "unique_domains": 12000 + int(ciclo * 900),
                    "nxdomain": 280 + int(68 * ciclo), "refused": 0, "servfail": int(3 * pulso)
                }.items():
                    valor("homelab_pihole_" + k, dns, v)
            sql = 'job="mssql",instance="sql.example.org:9399"'
            # El exportador puede responder HTTP 200 con cero o nueve métricas.
            fallo_sql = escenario == "caida"
            sin_sql = fallo_sql and 60 * 60 < edad <= 75 * 60
            if sql_local:
                sql = 'job="docker-local",instance="docker-local"'
                if os.getenv("FASE_DOCKER") != "1":
                    valor("up", sql, 1)
                if not sin_sql:
                    vieja = fallo_sql and 85 * 60 < edad <= 100 * 60
                    valor("homelab_docker_mssql_timestamp_seconds", sql, 0 if caida else t - (180 if vieja else 10))
            elif not sin_sql:
                valor("up", sql, int(not caida))
            if not sin_sql and not (fallo_sql and edad <= 30 * 60):
                if not (fallo_sql and edad <= 45 * 60):
                    valor("homelab_mssql_user_sessions", sql, 5 + int(ciclo * 10))
                    valor("homelab_mssql_requests", sql, 2 + int(actividad * 11))
                    valor("homelab_mssql_blocked_requests", sql, int(carga or 9000 <= edad < 9600))
                    valor("homelab_mssql_long_requests", sql, int(pulso > .75 or carga))
                    valor("homelab_mssql_uptime_seconds", sql, 21 * DIA - edad)
                valor("homelab_mssql_connections", sql, 4 + int(ciclo * 9))
                valor("homelab_mssql_tempdb_used_bytes", sql, (0.25 + .22 * ciclo + .6 * pulso) * GIB)
                valor("homelab_mssql_data_bytes", sql, (7 + (8 * HORA - edad) // 7200 * .25) * GIB)
                valor("homelab_mssql_log_bytes", sql, GIB)
                valor("homelab_mssql_log_used_bytes", sql, (.98 if carga else .12 + .5 * (s % HORA) / HORA) * GIB)
                for operacion, tasa, espera in (("read", 95, .002), ("write", 48, .004)):
                    ops = tasa * actividad
                    contador(f"homelab_mssql_{operacion}s_total", sql, ops, 60)
                    contador(f"homelab_mssql_{operacion}_stall_seconds_total", sql, ops * espera * (1 + pulso), 60)

        for host, dispositivo, interfaz, ram in (("proxmox", "nvme0n1", "nic0", 32),
                                               ("debian", "sda", "ens18", 16)):
            fisico = host == "proxmox"
            base = nodo if fisico else 'job="node",host="debian",instance="vm.example.org:9100"'
            valor("up", base, 1)
            valor("scrape_duration_seconds", base, 0.012 + 0.011 * ciclo)
            valor("scrape_samples_post_metric_relabeling", base, 820 if fisico else 645)
            valor("node_boot_time_seconds", base, fin - (24 if fisico else 19) * DIA)
            for i in range(4):
                cpu = base + f',cpu="{i}"'
                contador("node_cpu_seconds_total", cpu + ',mode="idle"', 1 - actividad + .015 * math.sin(i + s / 35))
                if fisico:
                    valor("node_cpu_scaling_frequency_hertz", cpu, 1e9 + 2.7e9 * actividad)
            for ventana in (1, 5, 15):
                valor(f"node_load{ventana}", base, 0.5 + 2 * ciclo + 5 * pulso / ventana)
            disponible = .02 if carga else (0.32 if fisico else 0.48) + .035 * math.sin(s / 1500) - .04 * ciclo
            for nombre, gib in (("MemTotal", ram), ("MemAvailable", disponible * ram),
                                ("Cached", .18 * ram), ("SwapTotal", 4), ("SwapFree", 3.8)):
                valor(f"node_memory_{nombre}_bytes", base, gib * GIB)

            fs = base + ',mountpoint="/",device="/dev/root",fstype="ext4"'
            total = 90 if fisico else 150
            libre = 0.01 if carga else (0.48 if fisico else 0.26) - (8 * HORA - edad) / (20 * DIA)
            for nombre, fraccion in (("size", 1), ("avail", libre), ("free", libre + .05)):
                valor(f"node_filesystem_{nombre}_bytes", fs, fraccion * total * GIB)

            disco = base + f',device="{dispositivo}"'
            for verbo, bytes_verbo, ops, latencia in (("read", "read", 680, .0005),
                                                     ("write", "written", 390, .0011)):
                tasa = ops * actividad
                contador(f"node_disk_{verbo}s_completed_total", disco, tasa)
                contador(f"node_disk_{verbo}_time_seconds_total", disco, tasa * latencia * (1 + pulso))
                contador(f"node_disk_{bytes_verbo}_bytes_total", disco, tasa * 16384)

            red = base + f',device="{interfaz}"'
            valor("node_network_up", red, 1)
            valor("node_network_speed_bytes", red, 125e6)
            for sentido, tasa in (("receive", 12e6), ("transmit", 4e6)):
                contador(f"node_network_{sentido}_bytes_total", red, tasa * actividad * (1 if fisico else .8))
                valor(f"node_network_{sentido}_errs_total", red, 0)
                valor(f"node_network_{sentido}_drop_total", red, int(edad < HORA and sentido == "receive"))

        valor("node_cpu_package_throttles_total", nodo + ',package="0"', int(carga))
        for i, etiqueta in enumerate(["Package id 0", *(f"Core {n}" for n in range(6)), "Composite"]):
            disco = etiqueta == "Composite"
            chip = "nvme_nvme0" if disco else "platform_coretemp_0"
            sensor = nodo + f',chip="{chip}",sensor="temp{1 if disco else i + 1}"'
            valor("node_hwmon_sensor_label", sensor + f',label="{etiqueta}"', 1)
            temp = 37 + 4 * ciclo if disco else 48 + 34 * actividad - i / 2 + math.sin(s / 67 + i)
            if i in (0, 4) and edad in (1830, 1815, 1800):
                temp = 85 if edad == 1815 else 68
            valor("node_hwmon_temp_celsius", sensor, 100 if carga and not disco else temp)
            valor("node_hwmon_temp_max_celsius", sensor, 81.85 if disco else 94)
            valor("node_hwmon_temp_crit_celsius", sensor, 84.85 if disco else 100)

        cadvisor = 'job="cadvisor",instance="vm.example.org:8085"'
        fallo = caida or 95 * 60 < edad <= 102 * 60
        valor("up", cadvisor, int(not fallo))
        valor("scrape_duration_seconds", cadvisor, 10 if fallo else 0.025 + 0.015 * ciclo)
        valor("scrape_samples_post_metric_relabeling", cadvisor, 0 if fallo else 12)
        if fallo:
            continue
        for i, (nombre, vcpu, gib) in enumerate((
            ("media-jellyfin-1", 1.8, 1.3), ("immich-server-1", 1.35, 1.8),
            ("overleaf-redis-1", .18, .24), ("media-sonarr-1", .45, .57),
            ("media-radarr-1", .31, .48), ("immich-postgres-1", .85, .95)
        )):
            recreado = i == 1 and edad < (600 if escenario == "reinicio" else 4 * HORA)
            cont = cadvisor + f',name="{nombre}",id="/docker/demo-{i}-{int(recreado)}"'
            contador("container_cpu_usage_seconds_total", cont + ',cpu="total"', vcpu * actividad * (1 + .21 * math.sin(s / 150 + i)))
            valor("container_memory_working_set_bytes", cont, gib * (1 + .08 * math.sin(s / 810 + i) + .1 * ciclo) * GIB)
    print("# EOF")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fin", type=int, default=int(time.time()) // 60 * 60,
                        help="Última muestra, tiempo Unix en segundos")
    parser.add_argument("--escenario", default="normal",
                        choices=["normal", "carga", "caida", "hueco", "reinicio", "sin-dram", "corto"],
                        help="carga o caída los últimos 15 min, hueco entre −30 y −10 min, "
                             "recreación hace 10 min, DRAM ausente o solo 1 h de datos")
    args = parser.parse_args()
    generar(args.fin, args.escenario)
