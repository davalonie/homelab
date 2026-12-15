# Inventario y matriz de conservación

Referencia Git `11138916cc05837058124a93817ec21bd6bce5bc`. Los números son los ID de panel de cada UID. Consulta las expresiones de partida en los desplegables. Los enlaces a los JSON muestran las expresiones nuevas.

Esta matriz describe las plantillas base. El [generador de la fase Docker](fase-docker.md) conserva las consultas del sistema operativo en 03b y traslada las de cAdvisor a 04. El UID de Debian se mantiene. El detalle 04c admite también las réplicas de los LXC.

Los originales usaban `homelab-prometheus`, etiqueta `homelab`, enlaces con rango a todos los dashboards de esa etiqueta y un enlace externo a `/disponibilidad`. Se mantiene la fuente y el acceso a Kuma. El menú **Explorar** agrupa la etiqueta y **Resumen** vuelve al inicio. Se conserva el intervalo inicial de 6 h. El refresco de página pasa de 30 s a 1 min. La frecuencia de adquisición sigue intacta.

## Homelab · Debian y Docker

UID `homelab-debian` · SHA-256 `abe2fd9e3a77695e1904417e5bb4366f9085b3016969db439d568503dc4cd5d1`

| ID conservado | Antes | Ahora |
| --- | --- | --- |
| 1 | CPU en uso | CPU en uso |
| 2 | Memoria del sistema | Memoria del sistema |
| 3 | Tráfico de las interfaces | Tráfico de las interfaces |
| 4 | Espacio disponible por montaje | Espacio disponible por montaje |
| 5 | Top 5 por CPU ahora | Top 5 · CPU |
| 6 | CPU por contenedor | CPU por contenedor |
| 7 | Top 5 por RAM ahora | Top 5 · RAM |
| 8 | RAM por contenedor | RAM por contenedor |
| 9 | Recogida de métricas | Recogida de métricas |

<details><summary>Variables y expresiones originales</summary>

```text
contenedor = label_values(container_memory_working_set_bytes{job="cadvisor",name!=""}, name)
montaje = label_values(node_filesystem_avail_bytes{job="node",host="debian",fstype!~"tmpfs|devtmpfs|overlay|squashfs|nsfs|ramfs"}, mountpoint)

1A · CPU
100 * (1 - avg(rate(node_cpu_seconds_total{job="node",host="debian",mode="idle"}[$__rate_interval])))

2A · En uso
(node_memory_MemTotal_bytes{job="node",host="debian"} - node_memory_MemAvailable_bytes{job="node",host="debian"}) / 1024^3

2B · Disponible
node_memory_MemAvailable_bytes{job="node",host="debian"} / 1024^3

2C · Caché de páginas
node_memory_Cached_bytes{job="node",host="debian"} / 1024^3

3A · Entrada · {{device}}
rate(node_network_receive_bytes_total{job="node",host="debian",device=~"en.*|eth[0-9]+|nic[0-9]+|wl.*"}[$__rate_interval])

3B · Salida · {{device}}
rate(node_network_transmit_bytes_total{job="node",host="debian",device=~"en.*|eth[0-9]+|nic[0-9]+|wl.*"}[$__rate_interval])

4A · {{mountpoint}}
node_filesystem_avail_bytes{job="node",host="debian",mountpoint=~"${montaje:regex}",fstype!~"tmpfs|devtmpfs|overlay|squashfs|nsfs|ramfs"} / 1024^3

5A · {{name}}
topk(5, sum by (name) (rate(container_cpu_usage_seconds_total{job="cadvisor",name!=""}[$__rate_interval])))

6A · {{name}}
sum by (name) (rate(container_cpu_usage_seconds_total{job="cadvisor",name!="",name=~"${contenedor:regex}"}[$__rate_interval]))

7A · {{name}}
topk(5, sum by (name) (container_memory_working_set_bytes{job="cadvisor",name!=""}) / 1024^3)

8A · {{name}}
sum by (name) (container_memory_working_set_bytes{job="cadvisor",name!="",name=~"${contenedor:regex}"}) / 1024^3

9A · Node Exporter
up{job="node",host="debian"}

9B · cAdvisor
up{job="cadvisor"}
```

</details>

## Homelab · Energía

UID `homelab-energia` · SHA-256 `0c205ec8585379e57df3cd7236c3111a335a2c2df9e1197e80bc33124e6e253c`

| ID conservado | Antes | Ahora |
| --- | --- | --- |
| 1 | Potencia reciente | Potencia reciente |
| 2 | Potencia media del periodo | Potencia media |
| 3 | Energía del periodo | Energía |
| 4 | Coste del periodo | Coste |
| 13 | Potencia reciente · CPU y DRAM | Picos · CPU y DRAM |
| 5 | Potencia media en 5 minutos | Potencia media en 5 minutos |
| 6 | Energía por día · UTC | Día · UTC |
| 7 | Coste anual · CPU y DRAM | Coste anual · CPU y DRAM |
| 12 | Cabecera con margen | Estimación · + ${margen} % |
| 8 | Potencia media | Potencia media |
| 9 | Energía del periodo | Energía |
| 10 | Coste del periodo | Coste |
| 11 | Proyección anual | Anual con margen |

<details><summary>Variables y expresiones originales</summary>

```text
tarifa = 0.20
margen = 10

1A · CPU + DRAM
(sum(irate(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1m])) + sum(irate(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1m])))

2A · Media
(sum(rate(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) + sum(rate(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range]))) and min(count_over_time({__name__=~"node_rapl_(package|dram)_joules_total",job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) >= (0.95 * $__range_s / 15)

3A · Energía
(sum(increase(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) + sum(increase(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range]))) / 3600000 and min(count_over_time({__name__=~"node_rapl_(package|dram)_joules_total",job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) >= (0.95 * $__range_s / 15)

4A · Coste
(sum(increase(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) + sum(increase(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range]))) / 3600000 * ${tarifa:raw} and min(count_over_time({__name__=~"node_rapl_(package|dram)_joules_total",job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) >= (0.95 * $__range_s / 15)

13A · CPU + DRAM
max_over_time((sum(irate(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1m])) + sum(irate(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1m])))[$__interval:15s])

5A · Procesador
sum(rate(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[5m]))

5B · DRAM
sum(rate(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[5m]))

6A · Procesador
sum(increase(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1d])) / 3600000 and min(count_over_time({__name__=~"node_rapl_(package|dram)_joules_total",job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1d])) >= (0.95 * 86400 / 15)

6B · DRAM
sum(increase(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1d])) / 3600000 and min(count_over_time({__name__=~"node_rapl_(package|dram)_joules_total",job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1d])) >= (0.95 * 86400 / 15)

7A · €/año
(sum(rate(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[7d])) + sum(rate(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[7d]))) * 8.76 * ${tarifa:raw} and min(count_over_time({__name__=~"node_rapl_(package|dram)_joules_total",job="node",host="proxmox",path=~".*/intel-rapl:.*"}[7d])) >= (0.95 * 604800 / 15) and sum(present_over_time(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1m] offset 7d)) and sum(present_over_time(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1m] offset 7d))

8A · Potencia media
((sum(rate(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) + sum(rate(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range]))) and min(count_over_time({__name__=~"node_rapl_(package|dram)_joules_total",job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) >= (0.95 * $__range_s / 15)) * (1 + ${margen:raw} / 100)

9A · Energía del periodo
((sum(increase(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) + sum(increase(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range]))) / 3600000 and min(count_over_time({__name__=~"node_rapl_(package|dram)_joules_total",job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) >= (0.95 * $__range_s / 15)) * (1 + ${margen:raw} / 100)

10A · Coste del periodo
((sum(increase(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) + sum(increase(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range]))) / 3600000 * ${tarifa:raw} and min(count_over_time({__name__=~"node_rapl_(package|dram)_joules_total",job="node",host="proxmox",path=~".*/intel-rapl:.*"}[$__range])) >= (0.95 * $__range_s / 15)) * (1 + ${margen:raw} / 100)

11A · Coste anual proyectado
((sum(rate(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[7d])) + sum(rate(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[7d]))) * 8.76 * ${tarifa:raw} and min(count_over_time({__name__=~"node_rapl_(package|dram)_joules_total",job="node",host="proxmox",path=~".*/intel-rapl:.*"}[7d])) >= (0.95 * 604800 / 15) and sum(present_over_time(node_rapl_package_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1m] offset 7d)) and sum(present_over_time(node_rapl_dram_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}[1m] offset 7d))) * (1 + ${margen:raw} / 100)
```

</details>

## Homelab · Proxmox y LXC

UID `homelab-hosts` · SHA-256 `086d1e2707941d23ccddf40283d991b6b94478371478a9585d78504696a067c1`

| ID conservado | Antes | Ahora |
| --- | --- | --- |
| 1 | CPU en uso | CPU en uso |
| 2 | Memoria del sistema | Memoria del sistema |
| 3 | Tráfico de las interfaces | Tráfico de las interfaces |
| 4 | Espacio disponible | Espacio disponible |
| 5 | Invitados de Proxmox | Invitados · ver detalle |
| 6 | CPU por invitado | CPU por invitado |
| 7 | Memoria por invitado | Memoria por invitado |
| 8 | Recogida de métricas | Recogida de métricas |

<details><summary>Variables y expresiones originales</summary>

```text
invitado = label_values(pve_guest_info{job="pve",type=~"lxc|qemu",template!="1"}, name)

1A · CPU
100 * (1 - avg(rate(node_cpu_seconds_total{job="node",host="proxmox",mode="idle"}[$__rate_interval])))

2A · En uso
(node_memory_MemTotal_bytes{job="node",host="proxmox"} - node_memory_MemAvailable_bytes{job="node",host="proxmox"}) / 1024^3

2B · Disponible
node_memory_MemAvailable_bytes{job="node",host="proxmox"} / 1024^3

3A · Entrada · {{device}}
rate(node_network_receive_bytes_total{job="node",host="proxmox",device=~"en.*|eth[0-9]+|nic[0-9]+|wl.*"}[$__rate_interval])

3B · Salida · {{device}}
rate(node_network_transmit_bytes_total{job="node",host="proxmox",device=~"en.*|eth[0-9]+|nic[0-9]+|wl.*"}[$__rate_interval])

4A · Raíz de Proxmox
node_filesystem_avail_bytes{job="node",host="proxmox",mountpoint="/"} / 1024^3

4B · local-lvm
(pve_disk_size_bytes{job="pve",id=~"storage/.+/local-lvm"} - pve_disk_usage_bytes{job="pve",id=~"storage/.+/local-lvm"}) / 1024^3

5A · Estado
max by (name) (pve_up{job="pve"} * on(instance,id) group_left(name) pve_guest_info{job="pve",type=~"lxc|qemu",template!="1",name=~"${invitado:regex}"})

5B · CPU
max by (name) (pve_cpu_usage_ratio{job="pve"} * on(instance,id) group_left(name) pve_guest_info{job="pve",type=~"lxc|qemu",template!="1",name=~"${invitado:regex}"} * 100)

5C · Memoria
max by (name) ((
  (pve_memory_usage_bytes{job="pve"} unless on(instance,id) pve_guest_info{job="pve",type="qemu",name="docker"})
  or on(instance,id)
  (pve_guest_info{job="pve",type="qemu",name="docker"} * on() group_left() (node_memory_MemTotal_bytes{job="node",host="debian"} - node_memory_MemAvailable_bytes{job="node",host="debian"}))
) * on(instance,id) group_left(name) pve_guest_info{job="pve",type=~"lxc|qemu",template!="1",name=~"${invitado:regex}"} / 1024^3)

5D · Asignada
max by (name) (pve_memory_size_bytes{job="pve"} * on(instance,id) group_left(name) pve_guest_info{job="pve",type=~"lxc|qemu",template!="1",name=~"${invitado:regex}"} / 1024^3)

6A · {{name}}
pve_cpu_usage_ratio{job="pve"} * on(instance,id) group_left(name) pve_guest_info{job="pve",type=~"lxc|qemu",template!="1",name=~"${invitado:regex}"} * 100

7A · {{name}}
(
  (pve_memory_usage_bytes{job="pve"} unless on(instance,id) pve_guest_info{job="pve",type="qemu",name="docker"})
  or on(instance,id)
  (pve_guest_info{job="pve",type="qemu",name="docker"} * on() group_left() (node_memory_MemTotal_bytes{job="node",host="debian"} - node_memory_MemAvailable_bytes{job="node",host="debian"}))
) * on(instance,id) group_left(name) pve_guest_info{job="pve",type=~"lxc|qemu",template!="1",name=~"${invitado:regex}"} / 1024^3

8A · Node Exporter · {{host}}
up{job="node",host="proxmox"}

8B · API Proxmox
up{job="pve"}
```

</details>

## Diferencias de presentación y selección

- Debian 5–8 filtra por origen y grupo. Con Todos y el único cAdvisor equivale al ranking y al histórico anteriores. La selección de contenedores sigue afectando al histórico, sin limitar el top del grupo. La leyenda completa está en el tooltip y el detalle se abre desde las barras.
- Debian 9 y Proxmox 8 conservan las dos consultas de recogida de cada vista en forma de cronología. La tabla de Proxmox enlaza por nombre y entrega uso y asignación en bytes con unidades IEC automáticas.
- Energía conserva todas las expresiones RAPL originales y sus ajustes de cálculo. La cabecera 12 es una fila nativa con el margen interpolado. El panel 6 conserva las barras y su intervalo UTC, con origen visual en cero. Véase la [regresión numérica](energia.md).

## Catálogo de métricas por dashboard

Las plantillas siguientes usan Prometheus. La vista adicional [Archivo energético](archivo.md) se materializa desde SQLite y no tiene consultas dinámicas. El [Resumen con Kuma](../propuestas/activar_kuma.py) conserva los ID de la plantilla y suma diez paneles con consultas reutilizadas de Disponibilidad. Cada enlace abre la especificación, incluidos filtros, unidades, variables, textos y rutas. Las familias se extraen de los selectores de cada JSON.

### [04c · Contenedor](../grafana/dashboards/contenedor.json)

8 consultas · servidor, contenedor.

`container_cpu_usage_seconds_total`, `container_memory_working_set_bytes`, `up`.

### [04 · Debian y Docker](../grafana/dashboards/debian.json)

19 consultas · servidor, proyecto, contenedor, montaje.

`container_cpu_usage_seconds_total`, `container_memory_working_set_bytes`, `node_boot_time_seconds`, `node_cpu_seconds_total`, `node_filesystem_avail_bytes`, `node_memory_Cached_bytes`, `node_memory_MemAvailable_bytes`, `node_memory_MemTotal_bytes`, `node_memory_SwapFree_bytes`, `node_memory_SwapTotal_bytes`, `node_network_receive_bytes_total`, `node_network_transmit_bytes_total`, `up`.

### [07 · Almacenamiento](../grafana/dashboards/discos.json)

24 consultas · solo tiempo.

`node_disk_read_bytes_total`, `node_disk_read_time_seconds_total`, `node_disk_reads_completed_total`, `node_disk_write_time_seconds_total`, `node_disk_writes_completed_total`, `node_disk_written_bytes_total`, `node_filesystem_avail_bytes`, `node_filesystem_free_bytes`, `node_filesystem_size_bytes`, `node_hwmon_temp_celsius`, `node_hwmon_temp_crit_celsius`, `node_hwmon_temp_max_celsius`, `pve_disk_size_bytes`, `pve_disk_usage_bytes`.

### [05 · Energía y temperatura](../grafana/dashboards/energia.json)

37 consultas · tarifa, margen.

`node_cpu_package_throttles_total`, `node_cpu_scaling_frequency_hertz`, `node_cpu_seconds_total`, `node_hwmon_sensor_label`, `node_hwmon_temp_celsius`, `node_hwmon_temp_crit_celsius`, `node_hwmon_temp_max_celsius`, `node_rapl_dram_joules_total`, `node_rapl_package_joules_total`.

### [02 · Proxmox](../grafana/dashboards/hosts.json)

32 consultas · invitado.

`node_boot_time_seconds`, `node_cpu_seconds_total`, `node_disk_read_bytes_total`, `node_disk_read_time_seconds_total`, `node_disk_reads_completed_total`, `node_disk_write_time_seconds_total`, `node_disk_writes_completed_total`, `node_disk_written_bytes_total`, `node_filesystem_avail_bytes`, `node_filesystem_size_bytes`, `node_load1`, `node_load15`, `node_load5`, `node_memory_MemAvailable_bytes`, `node_memory_MemTotal_bytes`, `node_memory_SwapFree_bytes`, `node_memory_SwapTotal_bytes`, `node_network_receive_bytes_total`, `node_network_transmit_bytes_total`, `pve_cpu_usage_limit`, `pve_cpu_usage_ratio`, `pve_disk_size_bytes`, `pve_disk_usage_bytes`, `pve_guest_info`, `pve_memory_size_bytes`, `pve_memory_usage_bytes`, `pve_up`, `up`.

### [03 · Invitado](../grafana/dashboards/invitado.json)

18 consultas · invitado.

`node_filesystem_avail_bytes`, `node_filesystem_free_bytes`, `node_filesystem_size_bytes`, `node_memory_MemAvailable_bytes`, `node_memory_MemTotal_bytes`, `pve_cpu_usage_limit`, `pve_cpu_usage_ratio`, `pve_disk_read_bytes_total`, `pve_disk_size_bytes`, `pve_disk_usage_bytes`, `pve_disk_written_bytes_total`, `pve_guest_info`, `pve_memory_size_bytes`, `pve_memory_usage_bytes`, `pve_network_receive_bytes_total`, `pve_network_transmit_bytes_total`, `pve_up`, `pve_uptime_seconds`.

### [06 · Red](../grafana/dashboards/red.json)

16 consultas · solo tiempo.

`node_network_receive_bytes_total`, `node_network_receive_drop_total`, `node_network_receive_errs_total`, `node_network_speed_bytes`, `node_network_transmit_bytes_total`, `node_network_transmit_drop_total`, `node_network_transmit_errs_total`, `node_network_up`, `pve_guest_info`, `pve_network_receive_bytes_total`, `pve_network_transmit_bytes_total`.

### [01 · Homelab](../grafana/dashboards/resumen.json)

26 consultas · tarifa.

`container_cpu_usage_seconds_total`, `container_memory_working_set_bytes`, `node_boot_time_seconds`, `node_cpu_seconds_total`, `node_filesystem_avail_bytes`, `node_filesystem_size_bytes`, `node_hwmon_temp_celsius`, `node_hwmon_temp_crit_celsius`, `node_hwmon_temp_max_celsius`, `node_memory_MemAvailable_bytes`, `node_memory_MemTotal_bytes`, `node_network_receive_bytes_total`, `node_network_transmit_bytes_total`, `node_rapl_dram_joules_total`, `node_rapl_package_joules_total`, `pve_guest_info`, `pve_up`, `scrape_duration_seconds`, `scrape_samples_post_metric_relabeling`, `up`.

### [13 · Copias verificadas](../opcionales/copias.json)

11 consultas · solo tiempo.

`homelab_backup_duration_seconds`, `homelab_backup_report_timestamp_seconds`, `homelab_backup_restore_test_timestamp_seconds`, `homelab_backup_retention_seconds`, `homelab_backup_schedule_enabled`, `homelab_backup_size_bytes`, `homelab_backup_success_timestamp_seconds`, `homelab_backup_verified_success`.

### [09 · Disponibilidad](../opcionales/kuma.json)

16 consultas · servicio.

`monitor_cert_days_remaining`, `monitor_cert_is_valid`, `monitor_response_time`, `monitor_status`, `up`.

### [04b · Docker Compose](../opcionales/motores.json)

21 consultas · motor, proyecto, servicio.

`homelab_docker_cpu_limit_cores`, `homelab_docker_cpu_seconds_total`, `homelab_docker_exited`, `homelab_docker_health`, `homelab_docker_memory_bytes`, `homelab_docker_memory_limit_bytes`, `homelab_docker_read_bytes_total`, `homelab_docker_receive_bytes_total`, `homelab_docker_recreations_total`, `homelab_docker_restarts_total`, `homelab_docker_running`, `homelab_docker_state`, `homelab_docker_stats_success`, `homelab_docker_success`, `homelab_docker_timestamp_seconds`, `homelab_docker_transmit_bytes_total`, `homelab_docker_unchecked`, `homelab_docker_unhealthy`, `homelab_docker_unmapped`, `homelab_docker_written_bytes_total`.

### [07b · Salud NVMe](../opcionales/nvme.json)

11 consultas · disco.

`homelab_nvme_available_spare_percent`, `homelab_nvme_capacity_bytes`, `homelab_nvme_critical_warning`, `homelab_nvme_healthy`, `homelab_nvme_media_errors_total`, `homelab_nvme_percentage_used`, `homelab_nvme_success`, `homelab_nvme_temperature_celsius`, `homelab_nvme_timestamp_seconds`.

### [08 · RustDesk y RD Panel](../opcionales/rustdesk.json)

12 consultas · solo tiempo.

`rdpanel_hbbr_relay_active_bytes`, `rdpanel_hbbr_relay_bandwidth_bits_per_second`, `rdpanel_hbbr_relay_sessions`, `rdpanel_hbbr_usage_errors_total`, `rdpanel_hbbr_usage_up`, `rdpanel_hbbs_poll_errors_total`, `rdpanel_hbbs_up`, `rdpanel_presence_known_devices`, `rdpanel_presence_online_devices`.

### [11 · Aplicaciones y datos](../opcionales/servicios.json)

28 consultas · solo tiempo.

`homelab_app_clients`, `homelab_app_dns_blocked`, `homelab_app_dns_queries`, `homelab_app_download_bytes_per_second`, `homelab_app_http_4xx_total`, `homelab_app_http_5xx_total`, `homelab_app_inbound_bytes_total`, `homelab_app_jobs_active`, `homelab_app_jobs_failed`, `homelab_app_jobs_waiting`, `homelab_app_library_album`, `homelab_app_login_events`, `homelab_app_login_failed_events`, `homelab_app_outbound_bytes_total`, `homelab_app_pending_requests`, `homelab_app_playing_sessions`, `homelab_app_queue_items`, `homelab_app_queued_tasks`, `homelab_app_read_success`, `homelab_app_read_timestamp_seconds`, `homelab_app_sessions`, `homelab_app_transcoding_sessions`, `homelab_app_upload_bytes_per_second`, `homelab_app_used_memory_bytes`, `up`.

### [10 · Bases de datos](../opcionales/sql.json)

25 consultas · solo tiempo.

`homelab_mssql_blocked_requests`, `homelab_mssql_connections`, `homelab_mssql_data_bytes`, `homelab_mssql_log_bytes`, `homelab_mssql_log_used_bytes`, `homelab_mssql_long_requests`, `homelab_mssql_read_stall_seconds_total`, `homelab_mssql_reads_total`, `homelab_mssql_requests`, `homelab_mssql_tempdb_used_bytes`, `homelab_mssql_uptime_seconds`, `homelab_mssql_user_sessions`, `homelab_mssql_write_stall_seconds_total`, `homelab_mssql_writes_total`, `up`.
