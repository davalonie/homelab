# OpenCloud

OpenCloud sincroniza carpetas entre el ordenador, el móvil y el servidor, y las muestra en una web. Es un solo contenedor y no usa base de datos aparte. Los archivos quedan en `OPENCLOUD_FILES_DIR/users/USUARIO` con su nombre y sus carpetas. La configuración, las claves y los datos internos están en `OPENCLOUD_STATE_DIR`. [Requisitos](https://docs.opencloud.eu/docs/admin/getting-started/requirements) · [Almacenamiento PosixFS](https://docs.opencloud.eu/docs/admin/configuration/storage/storage-posix)

## Primer arranque

Desde `stacks/opencloud/` en la VM Debian, prepara `.env` con `test -e .env || install -m 600 .env.example .env`.

- `OPENCLOUD_BIND` es la IP privada de la VM accesible desde Caddy. Restringe el puerto al proxy, porque habla HTTP.
- `OPENCLOUD_URL` es el origen HTTPS definitivo. El inicio de sesión depende de él, y el contenedor también tiene que poder abrirlo.
- `OPENCLOUD_ADMIN_PASSWORD` es la contraseña inicial de `admin`. Genera una con `openssl rand -base64 18`.
- En la plantilla de Caddy, configura `OPENCLOUD_HOST` y `OPENCLOUD_UPSTREAM`. [Configuración de Caddy y DNS](../../docs/tailscale.md)

Crea `OPENCLOUD_FILES_DIR`, `OPENCLOUD_STATE_DIR/config` y `OPENCLOUD_STATE_DIR/data` con el propietario de `OPENCLOUD_UID`. El sistema de archivos debe admitir atributos extendidos, como ext4 o XFS. Si el disco de los archivos no está montado, el contenedor no arranca.

```bash
docker compose config --quiet
docker compose up -d --wait
curl -fsS http://IP_DE_LA_VM:9200/status.php
```

Entra como `admin`, crea tu usuario en **Ajustes de administración → Usuarios** y usa ese en los clientes. El nombre de usuario da nombre a su carpeta. Decídelo antes de entrar por primera vez: si lo cambias después, OpenCloud crea otra carpeta personal y se ven las dos. [Cliente de escritorio](https://docs.opencloud.eu/docs/user/desktop-client/) · [Aplicación de Android](https://docs.opencloud.eu/docs/user/android-app/)

Con el servicio en marcha, añade y cambia los archivos desde la web o los clientes. Lo que se modifica a mano en el disco no aparece hasta reiniciar.

## Copia y recuperación

OpenCloud guarda los identificadores en atributos extendidos de cada archivo. Kopia y otras herramientas no los conservan: en una prueba con la versión 9.1.2, los archivos recuperados estaban enteros, pero OpenCloud respondía con error 500. [atributos.py](atributos.py) los guarda en un archivo aparte y los vuelve a poner.

1. Para el servicio con `docker compose stop` si quieres una copia consistente. [Guía de copias](https://docs.opencloud.eu/docs/admin/maintenance/backup)
2. Guarda los atributos con `python3 atributos.py guardar OPENCLOUD_FILES_DIR OPENCLOUD_STATE_DIR/atributos.jsonl`.
3. Copia `.env`, `OPENCLOUD_STATE_DIR` y `OPENCLOUD_FILES_DIR`. Arranca con `docker compose up -d --wait`.

Para recuperar un archivo suelto, sácalo de la copia y súbelo por la web. Para recuperarlo todo, con el servicio parado, restaura las dos carpetas, ejecuta `python3 atributos.py poner OPENCLOUD_FILES_DIR OPENCLOUD_STATE_DIR/atributos.jsonl` y arranca.

Sincronizar no sustituye a la copia: lo que borras en un equipo se borra también en el servidor.
