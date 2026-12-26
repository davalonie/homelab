# Immich

Fototeca con el servidor de Immich, aprendizaje automático por CPU, PostgreSQL 19 con VectorChord 1.5.0 y Valkey. Solo la web publica un puerto, `127.0.0.1:2283`. El servidor y el servicio de aprendizaje automático usan [Immich v4.0.1](https://github.com/immich-app/immich/releases/tag/v4.0.1) con modelos de revisión `v2`.

**Si ya usas PostgreSQL 14, lee la [migración](#migración-desde-immich-3-y-postgresql-14) antes de levantar el proyecto.** La imagen final presupone un directorio vacío o un clúster ya actualizado.

## Primer arranque

Desde `stacks/immich/` en la VM Debian, prepara el archivo privado con `test -e .env || install -m 600 .env.example .env`. En la primera instalación, genera la contraseña con `openssl rand -hex 32` y ponla en `DB_PASSWORD` antes de inicializar PostgreSQL.

- En el Compose base, `UPLOAD_LOCATION` contiene la fototeca completa, incluidos los originales, las miniaturas y los vídeos transcodificados.
- `DB_DATA_LOCATION` contiene PostgreSQL. Usa un sistema de archivos Linux en disco local, preferiblemente SSD. Para el servicio de aprendizaje automático en una VM x86, el modelo de CPU de Proxmox debe exponer al menos x86-64-v2. Immich recomienda 8 GB de RAM para su stack. [Requisitos de Immich](https://docs.immich.app/install/requirements/)
- `SERVER_CACHE_LOCATION` se monta en `/cache` del servidor. Elige un directorio propio en SSD. El servicio de aprendizaje automático usa otro volumen, `model-cache`, aunque la ruta dentro de ambos contenedores sea la misma.

Crea los directorios antes de arrancar. Estos comandos usan las rutas de la plantilla. Si las cambias, comprueba el montaje del disco y crea las rutas elegidas.

```bash
mkdir -p ./runtime/library ./runtime/postgres ./runtime/cache
docker compose config --quiet
docker compose up -d --wait
curl -fsS http://127.0.0.1:2283/api/server/ping
```

Abre el túnel `ssh -N -L 2283:127.0.0.1:2283 usuario@vm` desde tu equipo y entra en `http://localhost:2283`. La primera cuenta es administradora. Sube una foto de prueba, abre su miniatura y descarga el original.

## Fototeca en HDD y miniaturas en SSD

Añade [compose.hdd.yaml](compose.hdd.yaml) a `COMPOSE_FILE`. Prepara `UPLOAD_LOCATION` en el HDD y `THUMB_LOCATION`, `PROFILE_LOCATION`, `SERVER_CACHE_LOCATION` y `DB_DATA_LOCATION` en el SSD. El servidor recibe la fototeca en `/data` y dos montajes anidados en `/data/thumbs` y `/data/profile`. Las miniaturas incluyen las previsualizaciones. Vigila también el espacio libre del SSD.

En una migración conserva los marcadores `.immich` en las seis carpetas. Sigue la [guía de almacenamiento](../../docs/discos.md) para el arranque condicionado del servidor. Los demás servicios conservan su política de reinicio.

## Migración desde Immich 3 y PostgreSQL 14

La [guía de Immich v4](https://immich.app/blog/v4-migration) permite separar ambos cambios. Comprueba primero que VectorChord sea al menos 0.4 y actualiza las aplicaciones móviles antiguas a v3 o v4. Reserva espacio para la copia en frío y para los dos clústeres. Ensaya la restauración en un proyecto aislado sin puertos publicados y sin montar los datos de producción.

1. Mantén la configuración anterior mientras haces la copia. Detén el servidor con `systemctl stop homelab-immich.service` o, sin la unidad, `docker compose stop immich-server`. Con la base todavía activa genera un volcado privado con `pg_dump -Fc` y comprueba su catálogo con `pg_restore -l`. Detén `database` y conserva una copia en frío del clúster, la fototeca, los perfiles, las miniaturas, los archivos Compose y el entorno privado. Trabaja sobre una copia del clúster.
2. Crea la caché en el SSD y aplica el Compose nuevo conservando temporalmente la imagen anterior de PostgreSQL 14. Ejecuta `docker compose up -d --no-deps --wait database immich-machine-learning`. Con Valkey activo, prueba el servidor con `docker compose run -d --no-deps --name immich-verificacion immich-server`. Así no se publican los puertos del servidor durante las migraciones. Comprueba la versión desde el contenedor, el esquema y los recuentos. Detén y retira solo ese contenedor temporal antes de continuar.
3. Detén `database`. Usa temporalmente la imagen de migración que figura debajo y conserva el montaje en `/var/lib/postgresql/data`. Ejecuta `docker compose up -d --no-deps --wait database`. Verifica el final de la migración en los registros, el resultado de `SHOW data_directory` terminado en `/19` y la presencia de `14.bak`. Comprueba los recuentos antes de avanzar.
4. Vuelve a la imagen estable de PostgreSQL 19 del Compose y repite el arranque de la base. Prueba otra vez el servidor sin publicar puertos. Immich reconstruye los índices de búsqueda al conectar. Verifica VectorChord, `clip_index`, `face_index` y una consulta de búsqueda. Compara los originales y miniaturas con la copia mediante sumas de verificación.
5. Retira el contenedor de verificación y abre el acceso con `systemctl start homelab-immich.service` o con `docker compose up -d --wait immich-server` si no usas la unidad. Comprueba `/api/server/version`, `/api/server/ping` y el acceso a través del proxy. Conserva la copia y el clúster anterior.

Imagen temporal del paso 3

```yaml
image: ghcr.io/immich-app/postgres:19-vectorchord1.5.0-upgrade@sha256:2f889bba4bae8f4dea738d6211339cd062a9ff59793d8eeafc820e2874c4d5ed
```

### Reversión

Si debes volver atrás antes de reabrir el acceso, detén el servidor y la base, aparta el clúster migrado y restaura la copia en frío y la configuración previa. La carpeta `14.bak` puede contener ya el esquema de Immich 4. Para volver a Immich 3 usa la copia tomada antes del paso 2. Si ya hubo nuevas subidas, guarda primero el estado actual y reconcilia esas altas antes de restaurar.

## Copia y recuperación

Para una copia en frío, detén primero `homelab-immich.service` si usas la unidad del HDD y después todo el proyecto con `docker compose stop`. Copia `UPLOAD_LOCATION`, `DB_DATA_LOCATION` y `.env` a otro dispositivo, conservando propietarios y permisos. Incluye los directorios externos de perfiles y miniaturas si los has separado.

Con la unidad del HDD, arranca `database`, `redis` e `immich-machine-learning` con `docker compose up -d --wait database redis immich-machine-learning` y luego ejecuta `systemctl start homelab-immich.service`. En instalaciones sin la unidad usa `docker compose up -d --wait`. Las dos cachés se regeneran. Vuelve a crear el directorio de caché del servidor antes de arrancar si lo excluiste de la copia.

Restaura las carpetas de la misma copia en rutas vacías, recupera `.env` y arranca con las mismas imágenes. Comprueba que la cuenta conserva sus álbumes y descarga un original. Para recuperar desde un volcado lógico, Immich también guarda copias de la base bajo `UPLOAD_LOCATION/backups`. Los originales se recuperan desde la copia de la fototeca. [Recuperación de Immich](https://docs.immich.app/administration/backup-and-restore/)
