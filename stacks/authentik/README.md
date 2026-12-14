# Authentik

El [Compose](compose.yaml) incluye un servidor web, un proceso de trabajo y PostgreSQL. Las imágenes están fijadas por digest para que la instalación sea reproducible.

## Instalación

1. Crea el entorno con `test -e .env || install -m 600 .env.example .env`.
2. Genera valores independientes para `PG_PASS` y `AUTHENTIK_SECRET_KEY` y guárdalos en el archivo privado. Por ejemplo, ejecuta `openssl rand -hex 48` una vez por valor.
3. Configura `AUTHENTIK_BIND` según dónde se ejecute el proxy. La web utiliza el puerto HTTP 9000. [Acceso por HTTPS](../../docs/tailscale.md)
4. Ejecuta `docker compose config --quiet`, `docker compose up -d --wait` y `docker compose ps`. Completa la configuración inicial antes de habilitar el acceso de usuarios.

## Recuperación

Conserva el volumen de PostgreSQL, los directorios `data/`, `custom-templates/` y `certs/` y el archivo de entorno. Para recuperar las aplicaciones y los proveedores OIDC restaura la base y las claves de la misma instalación. [Copias y recuperación](../../docs/copias.md)
