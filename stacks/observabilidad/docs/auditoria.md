# Auditoría y alcance de la entrega

Esta referencia describe el estado previo a la ampliación. Consulta el [estado posterior](entrega.md) para conocer la retención activa y las fuentes incorporadas.

Revisión de solo lectura del 14 de diciembre de 2026. La [matriz](matriz.md) recoge los tres originales, sus SHA-256, las variables, los enlaces y todas las expresiones. El árbol de Git estaba limpio en `11138916cc05837058124a93817ec21bd6bce5bc`. Los ficheros desplegados coincidían en consultas y parámetros. Solo diferían la denominación del equipo en Energía y una descripción de montaje en Debian. Se conserva el diagrama original.

## Inventario funcional

Se contrastaron las plantillas con el hipervisor, servicios de systemd, Docker y el agente de la VM. Los recuentos son una instantánea, sin identificadores, direcciones ni listado de equipos privados.

- Proxmox VE 9.3.1, siete LXC y una VM en marcha. Servicios de red activos en LXC con Tailscale 1.104.7, Pi-hole FTL 6.9 y Caddy 2.11.9. Otros cuatro LXC tienen Docker. Ejecutan Authentik 2026.8.7 con PostgreSQL, el stack de observabilidad, RD Panel 0.30.0 y SQL Server 2025. Tres contenedores antiguos de RustDesk estaban detenidos. El panel activo proporciona las nuevas sondas.
- VM Debian con Docker y Node Exporter. Veinte contenedores en marcha con healthcheck positivo y dos detenidos, uno de inicialización y uno de VPN. La lista activa incluye los stacks de música, multimedia, Overleaf, Immich, Vaultwarden y cAdvisor. Ni una inicialización terminada ni una variante de red desactivada justifican por sí solas una alarma.
- Grafana 13.3.2 con base interna accesible según su API de salud. La versión y compilación coinciden con el laboratorio. Prometheus 3.16.0, Node Exporter 1.9.0 en ambos sistemas, cAdvisor 0.61.1, PVE Exporter 3.12.0, Uptime Kuma 2.5.12. Ninguna regla de evaluación de Prometheus configurada. No se consultaron credenciales, contactos, contenidos de aplicaciones ni bases de datos.
- Un dispositivo NVMe físico. SMART informó estado global correcto y sin errores de integridad en la lectura. Existen desgaste e histórico de aviso térmico en el dispositivo. Este último justifica vigilar el sensor compuesto aunque la lectura actual esté por debajo del umbral. Estas señales SMART no están en Prometheus.
- El planificador de copias de PVE devolvió una tarea deshabilitada. No se comprobó el resultado de otros mecanismos de copia ni la restaurabilidad. Revisa esta situación antes de considerar cubiertos los servicios.

## Series y frecuencia

Las cuatro recolecciones respondieron. Se consultaron destinos, estado TSDB, configuración de retención y grupos de reglas, además de PromQL. Valores redondeados de una observación, sujetos a cambios.

| Origen | Cadencia | Muestras tras filtros | Etiquetas y límites comprobados |
| --- | --- | ---: | --- |
| Node Exporter × 2 | 15 s | 5.554 en conjunto | `host`, `cpu`, `mode`, `device`, `fstype`, `mountpoint`, `chip`, `sensor`, `label`, `package`, `path` según familia. 50 interfaces en total antes de filtrar, incluidas las virtuales. |
| cAdvisor | 15 s | 40 | Veinte series de CPU con `cpu="total"` y veinte de RAM. `instance`, `name`, `id`, `image`. Los paneles agrupan por servidor y nombre. |
| PVE | 60 s | 329 | `instance,id` identifica el recurso. Ocho series de inventario añaden `name,type,template,node`. Cuatro almacenamientos, algunos sobre el mismo sistema. Se utiliza únicamente local-lvm para el indicador de pool. |

La cabeza de la TSDB contenía unas 5.943 series. Las duraciones observadas de scrape estuvieron entre 10 y 110 ms. No son percentiles. Configuración de 15 días o 4 GiB, según el primer límite alcanzado. El directorio ocupaba unos 500 MiB durante la revisión. Node y RAPL conservaban lecturas a 14 días. PVE y cAdvisor tenían lecturas a 13 días y no en el punto de 14 días. Un punto presente no demuestra continuidad. Para una semana se observó más del 99 % de muestras de espacio en ambas raíces. La tendencia de espacio **libre** fue positiva y la predicción se inhibió correctamente.

El fichero [provider.yaml](../grafana/provider.yaml) utiliza el proveedor de ficheros Homelab. Solo monta [grafana/dashboards](../grafana/dashboards). La [fuente](../grafana/datasource.yaml) utiliza proxy interno, UID fijo y paso de 15 s. No se modifican rutas, Compose, acceso a las bases ni límites de retención. Los tres UID originales siguen disponibles. Los dashboards especializados solo se encuentran en [opcionales](../opcionales).

## Qué se puede afirmar

| Clase | Alcance |
| --- | --- |
| **A · disponible** | Ocho vistas principales, con consultas ejecutadas contra los datos existentes. Se distingue la ejecución de invitados de la disponibilidad funcional. Véanse [galería y comprobaciones](galeria.md), [inventario de familias](matriz.md) y [sensores](energia.md). |
| **B · activar** | Sondas de Kuma y presencia agregada de RD Panel, nueva selección de etiquetas y familias de cAdvisor. Métricas locales de Authentik, Caddy y Tailscale aún fuera de Prometheus. |
| **C · instalar** | SQL Exporter con procedimiento de agregación, exportadores de las otras bases, SMART mediante un lector restringido y cAdvisor adicional por motor Docker en LXC si se justifica. |
| **D · integrar** | Informes verificados de copias, sesiones y errores de aplicaciones sin métricas nativas, DNS de Pi-hole, eventos de acceso y piloto de Loki/Alloy. Detalles en [integraciones](integraciones.md). |
| **E · sin base fiable** | Consumo de enchufe medido por RAPL, velocidad de ventilador sin señal, uso de disco interno de cualquier QEMU inferido de PVE, salud o reinicios Docker inferidos de CPU, usuarios individuales de RustDesk, equivalencia entre puertos abiertos y servicio funcional, copia correcta deducida de un fichero. |

### Descubrimiento adicional sin cambios

- Kuma respondió HTTP 401 en `/metrics`. En el código instalado se verificaron los estados 0/1/2/3, la última respuesta en milisegundos, las medias en segundos con etiqueta de ventana y las familias de certificado. No se extrajeron nombres ni valores de monitores. RD Panel sí permitió comprobar las nueve familias agregadas de la propuesta desde su espacio de red. El acceso desde Prometheus sigue pendiente.
- En la interfaz administrativa **local** de Caddy se observaron `caddy_config_last_reload_successful`, la fecha de recarga, peticiones administrativas y doce series de salud de destinos. Las peticiones administrativas no describen el tráfico de las aplicaciones. No expongas el puerto administrativo. Usa un listener de métricas aislado o un lector en el propio LXC.
- En Authentik se comprobaron trabajadores, tiempos de petición y 70 series de `authentik_tasks_queued` por actor y cola. No se dedujeron autenticaciones de esas series. En Tailscale se vieron bytes y paquetes de entrada y salida, descartes de salida, salud y rutas. Mantén fuera el detalle por par. Para DNS y fallos de acceso hace falta una fuente adicional filtrada.
- La vía de menor coste para SMART es un temporizador local que lea únicamente atributos numéricos de salud mediante `smartctl` ya instalado y escriba de forma atómica en textfile, si está habilitado. Privilegios de acceso al dispositivo solo para el lector, nunca para Grafana. No guardar número de serie ni salida bruta. Probar cada 15 min y medir el tiempo de ejecución. Como alternativa, [smartctl_exporter](https://github.com/prometheus-community/smartctl_exporter) añade un proceso permanente y acceso al disco. Presupuesto inicial opcional de 32–64 MiB sin medir. Para pérdida de paquetes, latencia externa y certificados adicionales, considerar [Blackbox Exporter](https://github.com/prometheus/blackbox_exporter) solo si Kuma resulta insuficiente. Usar destinos fijos y permisos ICMP únicamente para esa sonda.

## Impacto

No hay un proceso, volumen ni serie de recolección nueva por instalar para A. El coste incremental se concentra en las consultas de las vistas abiertas. Una pestaña con hasta 32 expresiones al minuto supone hasta 0,54 expresiones/s de media, con ráfagas al cargar, además de variables y navegación. Las series temporales suelen limitarse a 600 puntos y la de picos RAPL conserva 1.440. Las tablas y clasificaciones son instantáneas. Las tasas de PVE usan cinco minutos para su cadencia de un minuto. No se crean recording rules por anticipado. Si una consulta se repite y domina la latencia, mide primero su coste y prueba una regla en paralelo sin sustituir el cálculo energético.

Con una lectura de Docker en el LXC de 2 GiB de RAM, Grafana utilizaba unos 754 MiB, Kuma 247 MiB, Prometheus 123 MiB y PVE Exporter 49 MiB. El consumo de CPU de cada uno era inferior al 1 % en ese instante. Quedaban unos 16 GiB de disco. Estas cifras no miden el incremento futuro de los dashboards. Evita alojar ahí el piloto de registros. Para futuras fases mide un día antes y otro después, con el mismo número de pestañas y ventanas. Comprueba los [criterios de almacenamiento de Prometheus](https://prometheus.io/docs/prometheus/latest/storage/) y el presupuesto por proceso en [integraciones](integraciones.md).

## Criterios de diseño

Se siguió la progresión de síntomas a detalle de las [prácticas de Grafana](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/best-practices/) y la separación por subsistema de [Node Exporter Full](https://grafana.com/grafana/dashboards/1860-node-exporter-full/). Las filas nativas separan capas y preservan el tiempo. Los [enlaces de datos](https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/configure-data-links/) mantienen el recurso cuando tiene sentido. Los umbrales visuales de presión de CPU, RAM y disco son orientativos, 80/90/95 %. Una muestra aislada no demuestra saturación. El estado térmico sí usa umbrales de hardware. Las cronologías muestran el estado muestreado en cada punto. Al alejar la vista, contrasta los incidentes breves en una ventana más corta.
