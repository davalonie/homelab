# Centro de control

**Capturas de Grafana 13.3.2 con datos sintéticos.** Las curvas, nombres, fechas y cifras de las imágenes pertenecen al laboratorio. Todas las vistas usan componentes nativos. Se muestran en modo kiosco. El Resumen ampliado se muestra desplazado hasta la fila de disponibilidad. En las otras vistas se muestra el primer encuadre. Desplázate para consultar los paneles inferiores.

[![Resumen con datos sintéticos](capturas/resumen-1366.png)](capturas/resumen-1920.png)

## Antes y después

Las tres vistas comparten muestras y rango con sus originales. En la copia temporal de los originales se cambiaron UID, prefijo del título y etiqueta de navegación para que las dos colecciones coexistieran sin contaminar el menú. Pulsa una imagen para verla a tamaño completo.

| Antes | Después |
| --- | --- |
| [![Proxmox original](capturas/antes-hosts-1366.png)](capturas/antes-hosts-1366.png) | [![Proxmox actualizado](capturas/hosts-1366.png)](capturas/hosts-1366.png) |
| [![Debian original](capturas/antes-debian-1366.png)](capturas/antes-debian-1366.png) | [![Debian actualizado](capturas/fase1/debian-1366.png)](capturas/fase1/debian-1366.png) |
| [![Energía original](capturas/antes-energia-1366.png)](capturas/antes-energia-1366.png) | [![Energía actualizada](capturas/energia-1366.png)](capturas/energia-1366.png) |

## Galería por resolución

La [arquitectura acordada](arquitectura.md) indica cómo se repartirán las vistas futuras. Los títulos de las plantillas pendientes corresponden al laboratorio.

La galería documenta las primeras 16 vistas. El [mapa actual](arquitectura.md) recoge las **27 vistas desplegadas**. La [fase Docker](fase-docker.md) añadió el inventario global y separó el sistema operativo de la VM. Las ocho plantillas base conservan sus UID. El Resumen desplegado incorpora la fila de Kuma con el mismo UID que el original. Se añadieron Disponibilidad, Archivo energético, Docker Compose de la VM y cuatro LXC, Salud NVMe y RD Panel mediante el lector local. Las dos variantes de RustDesk comparten UID y solo se usa una a la vez. En la tabla, **A** identifica una vista activa, **B** una fuente nativa por habilitar, **C** un exportador adicional y **D** un lector o procesamiento local. Las capturas de las vistas pendientes muestran el diseño de laboratorio. La versión base del Resumen sigue siendo útil para instalar el stack sin Kuma.

| Dashboard | Clase | 1366 × 768 | 1920 × 1080 | 2560 × 1440 | 390 × 844 |
| --- | --- | --- | --- | --- | --- |
| [01 · Homelab base](../grafana/dashboards/resumen.json) | Base | [1366](capturas/resumen-1366.png) | [1920](capturas/resumen-1920.png) | [2560](capturas/resumen-2560.png) | [390](capturas/resumen-390.png) |
| [01 · Homelab con Docker y Kuma](fase-docker.md) | A | [1366](capturas/fase1/resumen-1366.png) | [1920](capturas/fase1/resumen-1920.png) | [2560](capturas/fase1/resumen-2560.png) | [390](capturas/fase1/resumen-390.png) |
| [01 · Fila de Kuma en Resumen](../propuestas/activar_kuma.py) | A | [1366](capturas/resumen-kuma-1366.png) | [1920](capturas/resumen-kuma-1920.png) | [2560](capturas/resumen-kuma-2560.png) | [390](capturas/resumen-kuma-390.png) |
| [02 · Proxmox](../grafana/dashboards/hosts.json) | A | [1366](capturas/hosts-1366.png) | [1920](capturas/hosts-1920.png) | [2560](capturas/hosts-2560.png) | [390](capturas/hosts-390.png) |
| [03 · Invitado](fase-docker.md) | A | [1366](capturas/fase1/invitado-1366.png) | [1920](capturas/fase1/invitado-1920.png) | [2560](capturas/fase1/invitado-2560.png) | [390](capturas/fase1/invitado-390.png) |
| [03b · VM Debian](fase-docker.md) | A | [1366](capturas/fase1/debian-1366.png) | [1920](capturas/fase1/debian-1920.png) | [2560](capturas/fase1/debian-2560.png) | [390](capturas/fase1/debian-390.png) |
| [04 · Docker](fase-docker.md) | A | [1366](capturas/fase1/docker-1366.png) | [1920](capturas/fase1/docker-1920.png) | [2560](capturas/fase1/docker-2560.png) | [390](capturas/fase1/docker-390.png) |
| [04b · Docker Compose](fase-docker.md) | A | [1366](capturas/fase1/motores-1366.png) | [1920](capturas/fase1/motores-1920.png) | [2560](capturas/fase1/motores-2560.png) | [390](capturas/fase1/motores-390.png) |
| [04c · Contenedor](fase-docker.md) | A | [1366](capturas/fase1/contenedor-1366.png) | [1920](capturas/fase1/contenedor-1920.png) | [2560](capturas/fase1/contenedor-2560.png) | [390](capturas/fase1/contenedor-390.png) |
| [05 · Energía y temperatura](../grafana/dashboards/energia.json) | A | [1366](capturas/energia-1366.png) | [1920](capturas/energia-1920.png) | [2560](capturas/energia-2560.png) | [390](capturas/energia-390.png) |
| [05b · Archivo energético](../historico/vista.py) | A | [1366](capturas/historico-1366.png) | [1920](capturas/historico-1920.png) | [2560](capturas/historico-2560.png) | [390](capturas/historico-390.png) |
| [06 · Red](fase-docker.md) | A | [1366](capturas/fase1/red-1366.png) | [1920](capturas/fase1/red-1920.png) | [2560](capturas/fase1/red-2560.png) | [390](capturas/fase1/red-390.png) |
| [06b · DNS](../colectores/envio/README.md) | A | [1366](capturas/dns-1366.png) | [1920](capturas/dns-1920.png) | [2560](capturas/dns-2560.png) | [390](capturas/dns-390.png) |
| [07 · Almacenamiento](../grafana/dashboards/discos.json) | A | [1366](capturas/discos-1366.png) | [1920](capturas/discos-1920.png) | [2560](capturas/discos-2560.png) | [390](capturas/discos-390.png) |
| [07b · Salud NVMe](../opcionales/nvme.json) | A | [1366](capturas/nvme-1366.png) | [1920](capturas/nvme-1920.png) | [2560](capturas/nvme-2560.png) | [390](capturas/nvme-390.png) |
| [08 · RustDesk por acceso directo, alternativa](../opcionales/rustdesk.json) | B | [1366](capturas/rustdesk-1366.png) | [1920](capturas/rustdesk-1920.png) | [2560](capturas/rustdesk-2560.png) | [390](capturas/rustdesk-390.png) |
| [08 · RD Panel mediante lector local](../colectores/vista_rdpanel.py) | A | [1366](capturas/rdpanel-local-1366.png) | [1920](capturas/rdpanel-local-1920.png) | [2560](capturas/rdpanel-local-2560.png) | [390](capturas/rdpanel-local-390.png) |
| [09 · Disponibilidad](../opcionales/kuma.json) | A | [1366](capturas/kuma-1366.png) | [1920](capturas/kuma-1920.png) | [2560](capturas/kuma-2560.png) | [390](capturas/kuma-390.png) |
| [10 · Bases de datos](../colectores/vista_sql.py) | A | [1366](capturas/sql-1366.png) | [1920](capturas/sql-1920.png) | [2560](capturas/sql-2560.png) | [390](capturas/sql-390.png) |
| [11 · Aplicaciones y datos](../opcionales/servicios.json) | D | [1366](capturas/servicios-1366.png) | [1920](capturas/servicios-1920.png) | [2560](capturas/servicios-2560.png) | [390](capturas/servicios-390.png) |

## Uso y comprobación por vista

El [catálogo](matriz.md) detalla las métricas y variables necesarias de cada JSON. Las consultas usan `homelab-prometheus`. El [archivo diario](archivo.md) usa un JSON privado generado a partir de SQLite. Sigue la [guía de despliegue y reversión](despliegue.md) para las plantillas y la guía de cada integración para activar su fuente. Al actualizar el Resumen con Kuma, vuelve a generar los dos JSON antes de instalar. Sustituir solo el Resumen por su plantilla base retiraría la sección de disponibilidad.

| Vista | Qué mirar y cómo interpretar | Prueba de aceptación |
| --- | --- | --- |
| 01 · Homelab | Recogida completa exige cuatro destinos presentes y correctos. Muestra ejecución de invitados, contenedores visibles, presión del nodo, temperatura, coste parcial con tarifa editable y actividad reciente. | Contrasta con `up`, abre Proxmox y vuelve mediante Resumen. Abre **Sondas** para el detalle de disponibilidad. La tarjeta superior de recogida solo evalúa los cuatro destinos de infraestructura. La segunda fila comprueba Kuma aparte. El enlace externo a su interfaz necesita la redirección de Caddy. |
| 02 · Proxmox | CPU, carga, RAM, swap, interfaces del host y pool. La tabla distingue uso de asignación. El selector admite varios invitados y filtra tabla e históricos. | Compara los nombres y estados con el hipervisor. Abre un invitado pulsando su nombre. En móvil desplaza la tabla horizontalmente para ver las columnas numéricas. |
| 03 · Invitado | Selector individual, ejecución, tiempo activo, vCPU, RAM, disco y tráfico virtual. Se mantiene la correspondencia heredada entre la VM de Docker y Debian. Para otra QEMU solo se presenta el disco interior si hay una fuente identificada. | Prueba un LXC y la VM. Contrasta RAM y raíz de esta última con Node Exporter. Comprueba que la comparativa global incluye a todos los invitados con CPU disponible al cambiar la selección. La swap de Debian está en 04. PVE no proporciona aquí swap ni IOPS por invitado. |
| 03b · VM Debian | Selecciona un montaje para revisar el sistema operativo. | Comprueba MemAvailable, intercambio y tráfico de la VM. |
| 04 · Docker | La cabecera reúne los cinco motores. Los filtros acotan las barras, la tabla de consumo y las seis gráficas. | Pulsa el proyecto o el contenedor en la tabla. La lista de imágenes es una fotografía fechada del conjunto. |
| 04b · Docker Compose | Elige un proyecto de cualquier motor. Cada línea representa uno de sus contenedores. | Comprueba los totales y la cronología de salud. La red compartida o un disco sin atribución pueden dejar huecos. |
| 04c · Contenedor | Elige primero un proyecto y luego un contenedor. Consulta su salud, límites, reinicios y recreaciones. | Pulsa Ver proyecto para volver a 04b. La comparación horaria requiere muestras anteriores. |
| 05 · Energía | [Medición, cálculo, estimación y proyección](energia.md) con tarifa y margen. El origen temporal es UTC. Comprueba los campos de zona si vienes de otra vista. | Usa Hoy · UTC y margen 0. Compara los dos costes del periodo. Revisa cobertura, límites, núcleos y frecuencia. [Así se ve un intervalo sin cobertura](capturas/energia-insuficiente.png). |
| 05b · Archivo energético | [Cierres diarios UTC](archivo.md), kWh de CPU y DRAM, calidad, tarifa documentada, subtotales por mes y año y estimación de capacidad. La fecha del último cierre sustituye al selector temporal. | Abre una fila anual, contrasta una jornada completa y revisa el denominador de días válidos. Si falta un precio en un día válido, su subtotal económico queda sin importe. |
| 06 · Red | Compara [entrada y salida por invitado](capturas/fase1/red-invitados-1366.png) en bits/s. Debajo se muestra el estado de las interfaces del nodo y de Debian a todo el ancho. Los volúmenes del periodo se expresan en bytes. | Comprueba los nombres de las interfaces. El adaptador virtual devolvió una velocidad negativa, por eso la capacidad se muestra solo para el físico positivo. |
| 06b · DNS | Resumen agregado de Pi-hole, consultas por segundo, bloqueo, caché, reenvíos y respuestas DNS. | Compara el estado de recogida con la disponibilidad en Kuma. Evita sumar las instantáneas de FTL. |
| 07 · Almacenamiento | La ocupación de raíz representa el espacio no disponible, incluida reserva. La gráfica de ocupado descuenta todo el espacio libre. Pool y raíces se solapan. IOPS y latencia usan solo dispositivos físicos. | Compara con `df` y PVE. Sin operaciones no hay latencia media. Sin siete días, cobertura suficiente o pendiente negativa del espacio libre no se muestra fecha de agotamiento. La autonomía en días es una extrapolación lineal. |
| 07b · Salud NVMe | El [lector de SMART](../colectores/README.md) muestra salud, desgaste, reserva y temperatura por alias de disco. La reserva del controlador y el espacio disponible del sistema de archivos son conceptos distintos. | Comprueba la vigencia de lectura, coteja con smartctl en origen y verifica que una ronda obsoleta oculta los valores. |
| 08 · RustDesk y RD Panel | [Nueve familias agregadas](integraciones.md) del panel. Presencia y relay condicionados a sondas correctas. Los bytes de sesiones abiertas pueden bajar. | Compara conocidos y en línea con el panel. Comprueba el ID y el relay por separado, sin exportar identidades. La presencia no describe todas las sesiones directas. |
| 09 · Disponibilidad | [Kuma](despliegue.md), estados por monitor y última latencia en ms. La proporción de observaciones disponibles incluye mantenimientos. Los huecos y el muestreo impiden leerla como SLA contractual. | Verifica que hay un alias por monitor incluido y que coinciden estado, hora de actualización y unidades. Pulsa una franja de Resumen y verifica el servicio y el periodo de destino. Compara una [caída de sonda](capturas/kuma-caida.png) con un [fallo de recogida](capturas/kuma-fuente.png). El histórico de Grafana empieza al activar el sondeo de Prometheus. La ausencia de una serie no confirma una pausa. |
| 10 · Bases de datos | [Lector privado de SQL Server](../colectores/sql.md) y dos procedimientos firmados. Sesiones, conexiones, actividad, bloqueos, solicitudes desde 5 s, TempDB, espacio de datos y registro, E/S y espera por operación. | Comprueba la recogida de SQL Server. «Parcial» conserva los indicadores recibidos. «Sin métricas» indica una respuesta vacía. Un fallo de recogida no demuestra que el motor se haya detenido. |
| 11 · Aplicaciones y datos | El [lector por servicio](aplicaciones.md) muestra conexiones y actividad de motores, tráfico, errores y métricas de aplicaciones. Usa alias sin datos personales. | Verifica cada productor por separado. Revisa lectura reciente y resultado de la recogida antes de contrastar con la aplicación. |

Para investigar un incidente con registros, el [piloto local de Loki y Alloy](integraciones.md) abre Explore con el servicio y el intervalo elegidos. Requiere una fuente privada antes de activar los enlaces en Grafana.
