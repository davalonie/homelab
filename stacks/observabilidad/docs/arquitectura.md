# Arquitectura acordada para Grafana

**Actualizado el 26 de diciembre de 2026.** Hay 28 vistas activas. La [galería](galeria.md) documenta la etapa anterior. Las once vistas de servicios se describen en [Servicios](servicios-activos.md). El diagrama inicial aún agrupa Debian y Docker.

| Nº | Vista | Alcance | Estado |
| --- | --- | --- | --- |
| 01 | Homelab | Resumen, disponibilidad y acceso al detalle | Activa |
| 02 | Proxmox | Host físico e invitados | Activa |
| 03 | Invitado | LXC o VM seleccionado | Activa |
| 03b | VM Debian | Sistema operativo, CPU, memoria, discos y red de la VM | Activa |
| 04 | Docker | Inventario de todos los motores, consumo y versiones de imágenes | Activa |
| 04b | Docker Compose | Un selector de proyecto y gráficas por contenedor | Activa en la VM y los LXC de observabilidad, Authentik, RustDesk y SQL Server |
| 04c | Contenedor | Proyecto y contenedor, salud, límites y comparación horaria | Activa en cinco motores. Cambios de imagen pendientes |
| 05 | Energía y temperatura | RAPL, estimaciones, costes y sensores | Activa |
| 05b | Archivo energético | Cierres UTC y comparativas a largo plazo | Activa |
| 06 | Red | Interfaces, tráfico y conectividad | Activa |
| 06b | DNS | Pi-hole y resolución | Activa mediante [envío de cifras agregadas](../colectores/envio/README.md) |
| 06c | Proxy inverso | Caddy, respuestas HTTP, latencia y certificados | Activa |
| 06d | VPN | Tailscale, rutas y tráfico del router de subred | Activa |
| 07 | Almacenamiento | Capacidad, rendimiento y evolución | Activa |
| 07b | Salud NVMe | SMART, reserva, temperatura y desgaste | Activa |
| 07c | [Salud HDD](../colectores/hdd.md) | SMART, reposo, mecánica y diagnóstico | Activa |
| 08 | RustDesk y RD Panel | Presencia y relay agregados | Activa |
| 08b | Seguridad de RustDesk | Autenticación, auditoría, avisos y contadores de red | Activa |
| 08c | Nginx | Respuestas web y API, tiempos, tráfico y eventos | Activa |
| 08d | Registro de actividad | Accesos, administración, motor, Nginx y episodios de descartes. Filtros de origen y resultado | Activa |
| 09 | Disponibilidad | Sondas de Uptime Kuma | Activa |
| 10 | Bases de datos | SQL Server y futuros motores de uso propio | Activa en SQL Server |
| 11 | Multimedia | Jellyfin, Navidrome, Requiem y Aurral | Activa |
| 11b | Gestión multimedia | Seerr, Radarr, Sonarr, Prowlarr y Bazarr | Activa |
| 11c | Descargas | qBittorrent, estado de Gluetun y FlareSolverr | Activa |
| 12 | Aplicaciones | Immich, Overleaf, Vaultwarden y otras herramientas personales | Activa |
| 13 | Identidad y seguridad | Authentik, actividad de acceso, tareas y PostgreSQL | Activa |
| 14 | Logs y diagnóstico | Reglas locales y eventos de Caddy, RustDesk y Nginx por servicio y periodo | Activa |

## Fase 1 · Docker e inventario de versiones

Desde **03 · Invitado**, pulsa **Estado**. En la VM puedes abrir Debian o Docker filtrado por la VM. Cada LXC con un único proyecto abre **04b**. En **04 · Docker** la tabla y los históricos reúnen la VM y los LXC. Pulsa una celda de Proyecto para comparar réplicas en **04b** o una de Contenedor para abrir su ficha en **04c**. Los enlaces conservan el periodo. El resumen mantiene un acceso independiente al histórico de cAdvisor.

SQL Server ya usa [Compose](../../sqlserver/README.md) con la misma imagen, licencia, identidad y almacenamiento. La observación del contenedor forma parte de 04. La vista [10 · Bases de datos](integraciones.md#c--sql-server-2025) distingue la actividad de la instancia del uso de ficheros de la base elegida. Tras el ensayo reversible se activó el [lector privado](../colectores/sql.md) con dos procedimientos firmados y una conexión local por minuto.

### Lista de imágenes declaradas

Desde la raíz del clon completo, con Python 3 y PyYAML, genera un CSV local de la revisión actual de Git.

```bash
mkdir -p private
(umask 077 && python3 -B stacks/observabilidad/tests/inventario_compose.py > "private/inventario-compose-$(git rev-parse --short HEAD).csv")
```

El informe lee las plantillas base `compose.yaml` y `compose.cadvisor.yaml` de `HEAD`. Incluye proyecto, servicio, imagen, etiqueta, digest y las relaciones explícitas de `depends_on`. Omite los overlays y los valores del entorno privado. Distingue la referencia predeterminada de Requiem y la base de compilación de Overleaf. Los cambios en TeX Live pueden afectar a la imagen final aunque se conserve la misma base.

Se contrastaron [dos inventarios privados de los cinco motores](fase-docker.md#comparar-dos-inventarios). El comparador local distingue los cambios de imagen, las recreaciones y los arranques observados. Registrar por separado la imagen en uso, la versión verificable de la aplicación, la fecha de creación de la imagen y la última recreación observada del contenedor. Mantener los identificadores completos en el inventario privado. Evitar etiquetas de Prometheus por paquete o vulnerabilidad.

Para revisar dependencias internas hará falta una lista de componentes de software (SBOM) de la imagen final por plataforma. Una etiqueta como `2025-latest` no permite deducir la revisión instalada. Marcar los componentes sin evidencia como pendientes de revisión. La comprobación de actualizaciones queda para otra fase.

## Criterios de navegación y alcance

- Mantener las 27 vistas activas, sus UID, enlaces, variables y periodos. Usar navegación común entre vistas relacionadas. Revisar la opción nativa de pestañas o un selector al diseñar cada familia.
- **10 es una única vista.** Empezar por SQL Server. Incorporar PostgreSQL, MySQL o MariaDB solo cuando se instalen como servicios que el usuario administra directamente. No crear un 10b para las bases internas. MongoDB de Overleaf, bases de Immich o Authentik y cachés internas quedan fuera del panel 10 y del plan de nuevos exportadores. Su consumo como contenedores sigue visible en 04b.
- Separar reproducción, gestión y descargas. La reserva 11c es exclusiva de descargas. Si una aplicación solo aporta disponibilidad, mantener su sonda en 09. Mostrar cada indicador funcional después de contrastar su fuente.
- El 14 recibe enlaces desde 06c con la aplicación y el periodo seleccionados. Separar ausencia de fuente, pérdida de eventos y ausencia de errores. Usar Prometheus para recuentos que exijan precisión y Loki para investigar casos.
- La vista 10 se genera con `colectores/vista_sql.py`. El JSON opcional sin transformar requiere SQL Exporter. La de servicios aporta ejemplos para varias familias y la de copias queda fuera del alcance. No importar en bloque las opcionales. Reservar 13 para identidad y seguridad. Las copias las gestiona el usuario.

## Ubicación de los servicios

La preferencia es mantener un único LXC de observabilidad con Grafana, Prometheus, Kuma, PVE Exporter, Loki y un solo Alloy. La [evaluación de centralización](centralizacion.md) separa las tareas locales imprescindibles de las que pueden trasladarse y cuantifica el coste del ensayo. El diseño no autoriza cambios de producción.
