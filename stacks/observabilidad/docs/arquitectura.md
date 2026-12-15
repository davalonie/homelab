# Arquitectura acordada para Grafana

**Diseño acordado el 15 de diciembre de 2026.** La [galería](galeria.md) refleja lo desplegado. El mapa incorpora la separación de Debian y Docker acordada para la fase 1. Hasta su despliegue, Grafana mantiene la vista conjunta **04 · Debian y Docker** que aparece en el diagrama.

| Nº | Vista | Alcance | Estado |
| --- | --- | --- | --- |
| 01 | Homelab | Resumen, disponibilidad y acceso al detalle | Activa |
| 02 | Proxmox | Host físico e invitados | Activa |
| 03 | Invitado | LXC o VM seleccionado | Activa |
| 03b | VM Debian | Sistema operativo, CPU, memoria, discos y red de la VM | En laboratorio |
| 04 | Docker | Inventario de todos los motores, consumo y versiones de imágenes | En laboratorio |
| 04b | Docker Compose | Motor, proyecto, servicio y salud de las réplicas | Activa en la VM y los LXC de observabilidad, Authentik y RustDesk |
| 04c | Contenedor | Detalle individual y cambios de imagen | Activa en la VM, pendiente en LXC |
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

## Fase 1 · Docker e inventario de versiones

Desde **03 · Invitado** se podrá abrir **03b · VM Debian** para consultar el sistema operativo o **04b · Docker Compose** para explorar los proyectos del motor seleccionado. **04 · Docker** reunirá la VM y los LXC, incluidos los contenedores independientes. **04c · Contenedor** mostrará el detalle de una réplica. Conservar los UID actuales, el rango temporal y las series históricas de cAdvisor.

La migración de SQL Server a [Compose](../../sqlserver/README.md) entra en la fase 1. Primero comprobar el despliegue, la imagen y la persistencia reales, ensayar la restauración y preparar la reversión. El cambio en producción requiere autorización y una ventana de interrupción. Mantener la versión del motor durante la migración. El panel 10 se abordará por separado.

### Lista de imágenes declaradas

Desde la raíz del clon completo, con Python 3 y PyYAML, genera un CSV local de la revisión actual de Git.

```bash
mkdir -p private
(umask 077 && python3 -B stacks/observabilidad/tests/inventario_compose.py > "private/inventario-compose-$(git rev-parse --short HEAD).csv")
```

El informe lee las plantillas base `compose.yaml` y `compose.cadvisor.yaml` de `HEAD`. Incluye proyecto, servicio, imagen, etiqueta, digest y las relaciones explícitas de `depends_on`. Omite los overlays y los valores del entorno privado. Distingue la referencia predeterminada de Requiem y la base de compilación de Overleaf. Los cambios en TeX Live pueden afectar a la imagen final aunque se conserve la misma base.

Se completó un [primer contraste privado por motor](fase-docker.md) y una prueba de navegación con cinco orígenes sintéticos. Registrar por separado la imagen en uso, la versión verificable de la aplicación, la fecha de creación de la imagen y la última recreación observada del contenedor. Mantener los identificadores completos en el inventario privado. Evitar etiquetas de Prometheus por paquete o vulnerabilidad.

Para revisar dependencias internas hará falta una lista de componentes de software (SBOM) de la imagen final por plataforma. Una etiqueta como `2025-latest` no permite deducir la revisión instalada. Marcar los componentes sin evidencia como pendientes de revisión. La comprobación de actualizaciones queda para otra fase.

## Criterios de navegación y alcance

- Mantener las 13 vistas activas, sus UID, enlaces, variables y periodos. Usar navegación común entre vistas relacionadas. Revisar la opción nativa de pestañas o un selector al diseñar cada familia.
- **10 es una única vista.** Empezar por SQL Server. Incorporar PostgreSQL, MySQL o MariaDB solo cuando se instalen como servicios que el usuario administra directamente. No crear un 10b para las bases internas. MongoDB de Overleaf, bases de Immich o Authentik y cachés internas quedan fuera del panel 10 y del plan de nuevos exportadores. Su consumo como contenedores sigue visible en 04b.
- Separar reproducción, gestión y descargas. La reserva 11c es exclusiva de descargas. Si una aplicación solo aporta disponibilidad, mantener su sonda en 09. Mostrar cada indicador funcional después de contrastar su fuente.
- El 14 recibirá enlaces de las vistas de servicio con la aplicación y el periodo seleccionados. Separar ausencia de fuente, pérdida de eventos y ausencia de errores. Usar Prometheus para recuentos que exijan precisión y Loki para investigar casos.
- Las plantillas actuales de laboratorio `sql.json`, `servicios.json` y `copias.json` son anteriores al reparto. La primera sirve de base para 10, la segunda aporta ejemplos para varias familias y la tercera queda fuera del alcance. No importar en bloque las opcionales. Reservar 13 para identidad y seguridad. Las copias las gestiona el usuario.

## Ubicación de los servicios

La preferencia es mantener un único LXC de observabilidad con Grafana, Prometheus, Kuma, PVE Exporter y, si el piloto lo permite, Loki y un solo Alloy. La [evaluación de centralización](centralizacion.md) separa las tareas locales imprescindibles de las que pueden trasladarse y cuantifica el coste del ensayo. El diseño no autoriza cambios de producción.
