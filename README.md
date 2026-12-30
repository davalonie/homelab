# Homelab

Proxmox VE aloja siete contenedores LXC y una máquina virtual Debian con Docker Compose. Tailscale proporciona acceso privado, Pi-hole resuelve los nombres internos, Caddy gestiona HTTPS y Authentik centraliza el inicio de sesión de las aplicaciones compatibles.

## Arquitectura

```mermaid
flowchart TD
    PVE[Proxmox VE] --> LXC[Contenedores LXC]
    PVE --> VM[VM Debian con Docker Compose]
    LXC --> Access[Tailscale · Pi-hole · Caddy · Authentik]
    LXC --> Tools[Observabilidad · RustDesk · SQL Server]
    VM --> Apps[Overleaf · Vaultwarden · OpenCloud · cAdvisor]
    VM --> Music[Requiem · Navidrome]
    VM --> Media[Jellyfin y gestión multimedia]
    VM --> Photos[Immich]
    Music -->|Canciones| USB[HDD USB en la VM]
    Media -->|Biblioteca y descargas| USB
    Photos -->|Originales y vídeos| USB
    Apps -->|Archivos de OpenCloud| USB
    VM -->|Sistemas, bases, cachés y miniaturas| SSD[NVMe]
```

Consulta el [esquema de almacenamiento](docs/discos.md) y la [arquitectura de observabilidad](stacks/observabilidad/README.md#arquitectura-de-observabilidad). Los [diagramas anteriores](Homelab%20completo.png) y el [diseño original](docs/arquitectura-original.png) se conservan como referencia histórica.

La VM recibe el disco USB mediante passthrough. Cada proyecto inicia los servicios que necesitan el disco después de comprobar el montaje.

El disco de bibliotecas contiene datos de uso diario. Para las [copias independientes](docs/copias.md) se contempla otro dispositivo y un destino externo cifrado para fotos, configuraciones y datos críticos. Las colecciones multimedia recuperables quedan fuera de ese plan.

## Servicios

Cada carpeta incluye su propia configuración y guía de uso. Puedes desplegar los servicios por separado.

| Servicio | Qué incluye |
| --- | --- |
| [Authentik](stacks/authentik/README.md) | Identidad y autenticación con PostgreSQL. |
| [Música](stacks/music/README.md) | Requiem y Navidrome, con [Authentik](stacks/music/README.md#authentik) opcional. |
| [Media](stacks/media/README.md) | Jellyfin, Seerr y herramientas de gestión de bibliotecas. |
| [Immich](stacks/immich/README.md) | Fototeca y procesamiento de imágenes. |
| [Vaultwarden](stacks/vaultwarden/README.md) | Gestor de contraseñas con SQLite. |
| [RustDesk](stacks/rustdesk/README.md) | Servidor de ID y relay, con una variante de [RD Panel](stacks/rustdesk/rdpanel/README.md). |
| [SQL Server](stacks/sqlserver/README.md) | Entorno de desarrollo con volumen persistente. |
| [Overleaf CE+](stacks/overleaf/README.md) | Edición colaborativa de documentos LaTeX. |
| [OpenCloud](stacks/opencloud/README.md) | Archivos sincronizados entre equipos y el servidor. |
| [Observabilidad](stacks/observabilidad/README.md) | Centro de control con Grafana, Prometheus, Uptime Kuma y energía Intel RAPL. |

## Centro de control

Grafana reúne **28 vistas verificadas**. [VM Debian y Docker](stacks/observabilidad/docs/fase-docker.md) tienen vistas independientes. Docker reúne los cinco motores de la VM y cuatro LXC. En **04** puedes comparar contenedores de todos los motores. **04b** muestra juntos los de un proyecto Compose y **04c** permite elegir un contenedor de ese proyecto. Los enlaces conservan el periodo. Desde Red, [06b · DNS](stacks/observabilidad/colectores/envio/README.md) muestra la actividad agregada de Pi-hole. [10 · Bases de datos](stacks/observabilidad/colectores/sql.md) muestra la actividad de SQL Server y el uso de datos y registro de la base propia. El resto de las vistas cubre Proxmox, invitados, energía, red, almacenamiento, salud del NVMe, disponibilidad y RustDesk con RD Panel.

En [Servicios y diagnóstico](stacks/observabilidad/docs/servicios-activos.md) se detallan el proxy inverso, la VPN, multimedia, descargas, aplicaciones, identidad y eventos de Caddy, RustDesk y Nginx. Desde **08 · RustDesk y RD Panel** se llega a **08b · Seguridad de RustDesk**, **08c · Nginx** y **08d · Registro de actividad**. El [HDD de bibliotecas](stacks/observabilidad/colectores/hdd.md) aparece en 07 y 07c. Prometheus evalúa veinte reglas locales.

La [galería de Grafana](stacks/observabilidad/docs/galeria.md) muestra capturas con datos sintéticos. El [archivo diario de energía](stacks/observabilidad/docs/archivo.md) conserva hasta cinco años de cierres en UTC.

[Entrega](stacks/observabilidad/docs/entrega.md) · [Auditoría](stacks/observabilidad/docs/auditoria.md) · [Conservación de paneles](stacks/observabilidad/docs/matriz.md) · [Pruebas](stacks/observabilidad/docs/pruebas.md) · [Despliegue por fases y reversión](stacks/observabilidad/docs/despliegue.md)

## Empezar

1. Abre la guía del servicio elegido y revisa sus requisitos de almacenamiento y red.
2. En su directorio, ejecuta `test -e .env || install -m 600 .env.example .env`. Sustituye los ejemplos por valores propios y prepara los secretos y volúmenes indicados en la guía.
3. Valida con `docker compose config --quiet`. Después del arranque comprueba los servicios con `docker compose ps`.

## Adaptar las plantillas

Consulta las guías de [virtualización con Proxmox](docs/proxmox.md), [acceso privado y HTTPS](docs/tailscale.md), [discos](docs/discos.md) y [copias de seguridad](docs/copias.md).

Las plantillas utilizan dominios y direcciones de ejemplo. Guarda las IP y los dominios reales, las contraseñas, las claves y los tokens en archivos privados excluidos de Git. Revisa los archivos nuevos y el contenido de `git diff --cached` antes de publicar.

[Licencia MIT](LICENSE)
