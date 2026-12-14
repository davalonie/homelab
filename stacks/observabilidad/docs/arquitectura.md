# Arquitectura acordada para Grafana

**Decisión de diseño del 15 de diciembre de 2026.** La [galería](galeria.md) refleja lo que existe hoy. Este mapa reserva el orden y el propósito de las vistas futuras. La implementación de nuevos paneles queda para después de decidir la arquitectura de recogida.

| Nº | Vista | Alcance | Estado |
| --- | --- | --- | --- |
| 01 | Homelab | Resumen, disponibilidad y acceso al detalle | Activa |
| 02 | Proxmox | Host físico e invitados | Activa |
| 03 | Invitado | LXC o VM seleccionado | Activa |
| 04 | Debian y Docker | VM, recursos, comparación de contenedores | Activa |
| 04b | Docker Compose | Motor, proyecto, servicio y salud de las réplicas | Activa en la VM |
| 04c | Contenedor | Detalle de un contenedor | Activa |
| 05 | Energía y temperatura | RAPL, estimaciones, costes y sensores | Activa |
| 05b | Archivo energético | Cierres UTC y comparativas a largo plazo | Activa |
| 06 | Red | Interfaces, tráfico y conectividad | Activa |
| 06b | DNS | Pi-hole y resolución | Prevista |
| 06c | Proxy inverso | Caddy, respuestas HTTP, latencia y certificados | Prevista |
| 06d | VPN | Tailscale, según las señales verificadas | Condicionada |
| 07 | Almacenamiento | Capacidad, rendimiento y evolución | Activa |
| 07b | Salud NVMe | SMART, reserva, temperatura y desgaste | Activa |
| 08 | RustDesk y RD Panel | Presencia y relay agregados | Activa |
| 09 | Disponibilidad | Sondas de Uptime Kuma | Activa |
| 10 | Bases de datos | SQL Server y futuros motores de uso propio | Prevista |
| 11 | Multimedia | Jellyfin, Navidrome, Requiem y Aurral | Prevista |
| 11b | Gestión multimedia | Seerr, Radarr, Sonarr, Prowlarr y Bazarr | Prevista |
| 11c | Descargas | qBittorrent y FlareSolverr si hay señales útiles | Prevista |
| 12 | Aplicaciones | Immich, Overleaf, Vaultwarden y otras herramientas personales | Prevista |
| 13 | Identidad y seguridad | Authentik, accesos, OIDC y eventos agregados | Prevista |
| 14 | Logs y diagnóstico | Filtros por equipo, invitado, contenedor, aplicación, gravedad y periodo | Piloto de recogida local |

## Criterios de navegación y alcance

- Mantener las 13 vistas activas, sus UID, enlaces, variables y periodos. Usar navegación común entre vistas relacionadas. Revisar la opción nativa de pestañas o un selector al diseñar cada familia.
- **10 es una única vista.** Empezar por SQL Server. Incorporar PostgreSQL, MySQL o MariaDB solo cuando se instalen como servicios que el usuario administra directamente. No crear un 10b para las bases internas. MongoDB de Overleaf, bases de Immich o Authentik y cachés internas quedan fuera del panel 10 y del plan de nuevos exportadores. Su consumo como contenedores sigue visible en 04b.
- Separar reproducción, gestión y descargas. La reserva 11c es exclusiva de descargas. Si una aplicación solo aporta disponibilidad, mantener su sonda en 09. Mostrar cada indicador funcional después de contrastar su fuente.
- El 14 recibirá enlaces de las vistas de servicio con la aplicación y el periodo seleccionados. Separar ausencia de fuente, pérdida de eventos y ausencia de errores. Usar Prometheus para recuentos que exijan precisión y Loki para investigar casos.
- Las plantillas actuales de laboratorio `sql.json`, `servicios.json` y `copias.json` son anteriores al reparto. La primera sirve de base para 10, la segunda aporta ejemplos para varias familias y la tercera queda fuera del alcance. No importar en bloque las opcionales. Reservar 13 para identidad y seguridad. Las copias las gestiona el usuario.

## Ubicación de los servicios

La preferencia es mantener un único LXC de observabilidad con Grafana, Prometheus, Kuma, PVE Exporter y, si el piloto lo permite, Loki y un solo Alloy. La [evaluación de centralización](centralizacion.md) separa las tareas locales imprescindibles de las que pueden trasladarse y cuantifica el coste del ensayo. El diseño no autoriza cambios de producción.
