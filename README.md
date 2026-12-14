# Homelab

Proxmox permite separar los servicios de acceso e identidad en contenedores LXC y alojar las aplicaciones en una máquina virtual Debian con Docker Compose. Tailscale proporciona acceso privado, Pi-hole resuelve los nombres, Caddy termina HTTPS y Authentik gestiona el inicio de sesión de las aplicaciones compatibles.

## Arquitectura

![Diagrama del homelab con el acceso remoto, los servicios y el almacenamiento](Homelab%20completo.png)

El diagrama muestra el diseño original. La guía de música ya utiliza Requiem en lugar de Armonía. La tabla incluye también RD Panel y SQL Server, incorporados después de crear el mapa.

## Servicios

Cada carpeta incluye su propia configuración y guía de uso. Puedes desplegar los servicios por separado.

| Servicio | Qué incluye |
| --- | --- |
| [Authentik](stacks/authentik/README.md) | Identidad y autenticación con PostgreSQL. |
| [Música](stacks/music/README.md) | Requiem, Navidrome y Aurral, con [Last.fm](stacks/music/README.md#lastfm) opcional. |
| [Media](stacks/media/README.md) | Jellyfin, Seerr y herramientas de gestión de bibliotecas. |
| [Immich](stacks/immich/README.md) | Fototeca y procesamiento de imágenes. |
| [Vaultwarden](stacks/vaultwarden/README.md) | Gestor de contraseñas con SQLite. |
| [RustDesk](stacks/rustdesk/README.md) | Servidor de ID y relay, con una variante de [RD Panel](stacks/rustdesk/rdpanel/README.md). |
| [SQL Server](stacks/sqlserver/README.md) | Entorno de desarrollo con volumen persistente. |
| [Overleaf CE+](stacks/overleaf/README.md) | Edición colaborativa de documentos LaTeX. |
| [Observabilidad](stacks/observabilidad/README.md) | Centro de control con Grafana, Prometheus, Uptime Kuma y energía Intel RAPL. |

## Centro de control

Los [ocho dashboards principales](stacks/observabilidad/docs/galeria.md) conectan el resumen con el nodo físico, los invitados, los contenedores, la red, el almacenamiento y la energía. Se han verificado trece vistas en total, incluidas Disponibilidad, Archivo energético, RD Panel, Docker Compose en la VM y Salud NVMe. La galería usa datos sintéticos. El [archivo diario de energía](stacks/observabilidad/docs/archivo.md) permite conservar cierres UTC durante cinco años. La [guía de despliegue](stacks/observabilidad/docs/despliegue.md) separa las vistas básicas de las integraciones con Kuma, RustDesk, SQL Server, motores Docker, NVMe y aplicaciones. Consulta el [estado de las pruebas](stacks/observabilidad/docs/entrega.md).

[Entrega](stacks/observabilidad/docs/entrega.md) · [Auditoría](stacks/observabilidad/docs/auditoria.md) · [Conservación de paneles](stacks/observabilidad/docs/matriz.md) · [Pruebas](stacks/observabilidad/docs/pruebas.md) · [Despliegue por fases y reversión](stacks/observabilidad/docs/despliegue.md)

## Empezar

1. Abre la guía del servicio elegido y revisa sus requisitos de almacenamiento y red.
2. En su directorio, ejecuta `test -e .env || install -m 600 .env.example .env`. Sustituye los ejemplos por valores propios y prepara los secretos y volúmenes indicados en la guía.
3. Valida con `docker compose config --quiet`. Después del arranque comprueba los servicios con `docker compose ps`.

## Adaptar las plantillas

Consulta las guías de [virtualización con Proxmox](docs/proxmox.md), [acceso privado y HTTPS](docs/tailscale.md), [discos](docs/discos.md) y [copias de seguridad](docs/copias.md).

Las plantillas utilizan dominios y direcciones de ejemplo. Guarda las IP y los dominios reales, las contraseñas, las claves y los tokens en archivos privados excluidos de Git. Revisa los archivos nuevos y el contenido de `git diff --cached` antes de publicar.

[Licencia MIT](LICENSE)
