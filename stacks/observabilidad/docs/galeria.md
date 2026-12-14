# Centro de control

**Capturas de Grafana 13.3.2 con datos sintéticos.** Las curvas, nombres, fechas y cifras de las imágenes pertenecen al laboratorio. Todas las vistas usan componentes nativos. Se muestran en modo kiosco. Las imágenes son del primer encuadre. Los paneles inferiores se consultan desplazándose por cada vista.

[![Resumen con datos sintéticos](capturas/resumen-1366.png)](capturas/resumen-1920.png)

## Antes y después

Las tres vistas comparten muestras y rango con sus originales. En la copia temporal de los originales se cambiaron UID, prefijo del título y etiqueta de navegación para que las dos colecciones coexistieran sin contaminar el menú. Pulsa una imagen para verla a tamaño completo.

| Antes | Después |
| --- | --- |
| [![Proxmox original](capturas/antes-hosts-1366.png)](capturas/antes-hosts-1366.png) | [![Proxmox actualizado](capturas/hosts-1366.png)](capturas/hosts-1366.png) |
| [![Debian original](capturas/antes-debian-1366.png)](capturas/antes-debian-1366.png) | [![Debian actualizado](capturas/debian-1366.png)](capturas/debian-1366.png) |
| [![Energía original](capturas/antes-energia-1366.png)](capturas/antes-energia-1366.png) | [![Energía actualizada](capturas/energia-1366.png)](capturas/energia-1366.png) |

## Galería por resolución

| Dashboard | Clase | 1366 × 768 | 1920 × 1080 | 2560 × 1440 | 390 × 844 |
| --- | --- | --- | --- | --- | --- |
| [01 · Homelab](../grafana/dashboards/resumen.json) | A | [1366](capturas/resumen-1366.png) | [1920](capturas/resumen-1920.png) | [2560](capturas/resumen-2560.png) | [390](capturas/resumen-390.png) |
| [02 · Proxmox](../grafana/dashboards/hosts.json) | A | [1366](capturas/hosts-1366.png) | [1920](capturas/hosts-1920.png) | [2560](capturas/hosts-2560.png) | [390](capturas/hosts-390.png) |
| [03 · Invitado](../grafana/dashboards/invitado.json) | A | [1366](capturas/invitado-1366.png) | [1920](capturas/invitado-1920.png) | [2560](capturas/invitado-2560.png) | [390](capturas/invitado-390.png) |
| [04 · Debian y Docker](../grafana/dashboards/debian.json) | A | [1366](capturas/debian-1366.png) | [1920](capturas/debian-1920.png) | [2560](capturas/debian-2560.png) | [390](capturas/debian-390.png) |
| [04b · Contenedor](../grafana/dashboards/contenedor.json) | A | [1366](capturas/contenedor-1366.png) | [1920](capturas/contenedor-1920.png) | [2560](capturas/contenedor-2560.png) | [390](capturas/contenedor-390.png) |
| [05 · Energía y temperatura](../grafana/dashboards/energia.json) | A | [1366](capturas/energia-1366.png) | [1920](capturas/energia-1920.png) | [2560](capturas/energia-2560.png) | [390](capturas/energia-390.png) |
| [06 · Red](../grafana/dashboards/red.json) | A | [1366](capturas/red-1366.png) | [1920](capturas/red-1920.png) | [2560](capturas/red-2560.png) | [390](capturas/red-390.png) |
| [07 · Almacenamiento](../grafana/dashboards/discos.json) | A | [1366](capturas/discos-1366.png) | [1920](capturas/discos-1920.png) | [2560](capturas/discos-2560.png) | [390](capturas/discos-390.png) |
| [08 · SQL Server](../opcionales/sql.json) | C | [1366](capturas/sql-1366.png) | [1920](capturas/sql-1920.png) | [2560](capturas/sql-2560.png) | [390](capturas/sql-390.png) |
| [09 · RustDesk y RD Panel](../opcionales/rustdesk.json) | B | [1366](capturas/rustdesk-1366.png) | [1920](capturas/rustdesk-1920.png) | [2560](capturas/rustdesk-2560.png) | [390](capturas/rustdesk-390.png) |
| [10 · Disponibilidad](../opcionales/kuma.json) | B | [1366](capturas/kuma-1366.png) | [1920](capturas/kuma-1920.png) | [2560](capturas/kuma-2560.png) | [390](capturas/kuma-390.png) |
| [13 · Copias verificadas](../opcionales/copias.json) | D | [1366](capturas/copias-1366.png) | [1920](capturas/copias-1920.png) | [2560](capturas/copias-2560.png) | [390](capturas/copias-390.png) |

## Uso y comprobación por vista

El [catálogo](matriz.md) detalla las métricas y variables necesarias de cada JSON. La fuente común es `homelab-prometheus`. Para instalar, actualizar o revertir cualquiera de las vistas A sigue [la fase de dashboards](despliegue.md). Para las otras cuatro, valida la fuente por separado y usa [la fase opcional](despliegue.md). Comprueba el resultado de cada cambio con la última columna.

| Vista | Qué mirar y cómo interpretar | Prueba de aceptación |
| --- | --- | --- |
| 01 · Homelab | Recogida completa exige cuatro destinos presentes y correctos. Muestra ejecución de invitados, contenedores visibles, presión del nodo, temperatura, coste parcial con tarifa editable y actividad reciente. | Contrasta con `up`, abre Proxmox y vuelve mediante Resumen. Para disponibilidad externa abre Kuma. El enlace necesita la redirección de Caddy. |
| 02 · Proxmox | CPU, carga, RAM, swap, interfaces del host y pool. La tabla distingue uso de asignación. El selector admite varios invitados y filtra tabla e históricos. | Compara los nombres y estados con el hipervisor. Abre un invitado pulsando su nombre. En móvil desplaza la tabla horizontalmente para ver las columnas numéricas. |
| 03 · Invitado | Selector individual, ejecución, tiempo activo, vCPU, RAM, disco y tráfico virtual. Se mantiene la correspondencia heredada entre la VM de Docker y Debian. Para otra QEMU solo se presenta el disco interior si hay una fuente identificada. | Prueba un LXC y la VM. Contrasta RAM y raíz de esta última con Node Exporter. La swap de Debian está en 04. PVE no proporciona aquí swap ni IOPS por invitado. |
| 04 · Debian y Docker | Selecciona servidor de cAdvisor, grupo por prefijo, contenedores y montaje. El grupo acota el ranking. El selector de contenedores filtra las curvas. Bajo ellas permanecen los recursos de Debian. | Contrasta los cinco primeros con Prometheus, apunta a las curvas para ver el nombre y abre una barra. En periodos de recreación pueden coincidir dos identificadores del mismo nombre. |
| 04b · Contenedor | CPU en núcleos, memoria de trabajo, pico y comparación con una hora antes. Conserva servidor y nombre. | Selecciona otro contenedor y comprueba el regreso a Docker. La curva desplazada requiere muestras anteriores. La disponibilidad inferior corresponde a cAdvisor. |
| 05 · Energía | [Medición, cálculo, estimación y proyección](energia.md) con tarifa y margen. El origen temporal es UTC. Comprueba los campos de zona si vienes de otra vista. | Usa Hoy · UTC y margen 0. Compara los dos costes del periodo. Revisa cobertura, límites, núcleos y frecuencia. [Así se ve un intervalo sin cobertura](capturas/energia-insuficiente.png). |
| 06 · Red | Tráfico de acceso, capacidad física, transferencia del rango, errores, descartes, enlace y tráfico PVE. Las capas se ven separadas. | Comprueba los nombres de las interfaces. El adaptador virtual devolvió una velocidad negativa, por eso la capacidad se muestra solo para el físico positivo. |
| 07 · Almacenamiento | La ocupación de raíz representa el espacio no disponible, incluida reserva. La gráfica de ocupado descuenta todo el espacio libre. Pool y raíces se solapan. IOPS y latencia usan solo dispositivos físicos. | Compara con `df` y PVE. Sin operaciones no hay latencia media. Sin siete días, cobertura suficiente o pendiente negativa del espacio libre no se muestra fecha de agotamiento. La autonomía en días es una extrapolación lineal. |
| 08 · SQL Server | [SQL Exporter](integraciones.md) y procedimiento firmado. Sesiones, actividad, bloqueos, solicitudes desde 5 s y tiempo activo del motor. | Compara con una segunda sesión controlada. Si el exportador responde pero el motor no publica datos, no asumas inactividad. |
| 09 · RustDesk y RD Panel | [Nueve familias agregadas](integraciones.md) del panel. Presencia y relay condicionados a sondas correctas. Los bytes de sesiones abiertas pueden bajar. | Compara conocidos y en línea con el panel. Comprueba el ID y el relay por separado, sin exportar identidades. La presencia no describe todas las sesiones directas. |
| 10 · Disponibilidad | [Kuma](despliegue.md), estados por monitor y última latencia en ms. La proporción de observaciones disponibles incluye mantenimientos. Los huecos y el muestreo impiden leerla como SLA contractual. | Verifica que hay un alias por monitor incluido y que coinciden estado, hora de actualización y unidades. El resumen de infraestructura enlaza a Kuma y el menú Explorar descubre esta vista al provisionarla. |
| 13 · Copias verificadas | [Adaptador de informes](integraciones.md). Éxito exige resultado e integridad. Los informes de dos horas o más se marcan fuera de plazo. Tamaño y duración corresponden al último intento. | Exige un productor por servicio con actualización al menos horaria. Coteja cobertura contra el inventario privado. La ausencia de una restauración de prueba nunca se interpreta como éxito. |

Los números 11 y 12 quedan disponibles para aplicaciones y registros cuando existan datos adecuados. La [propuesta de integración](integraciones.md) explica qué comprobar primero. No se provisionan vistas vacías.
