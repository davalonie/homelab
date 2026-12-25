# Stack de música

Requiem sirve la web y la API y prepara las recomendaciones, y Navidrome guarda las bibliotecas. Compose solo publica Requiem, en `MUSIC_BIND:MUSIC_PORT`. El móvil entra por el origen HTTPS privado de la instalación.

El Compose base corresponde a la versión publicada de Requiem que indica `versions.lock`. La variante de almacenamiento es propia del homelab. La plantilla fija la imagen por digest y toma las direcciones de la red OIDC del entorno privado. La documentación completa está en el repositorio de Requiem: [instalación](https://github.com/davalonie/requiem/blob/v1.0.0-rc.2/docs/installation.md), [cuentas y archivos](https://github.com/davalonie/requiem/blob/v1.0.0-rc.2/docs/access.md) y [Authentik](https://github.com/davalonie/requiem/blob/v1.0.0-rc.2/docs/authentik.md).

## Instalar

En la VM Debian necesitas Docker Engine y Compose v2. La imagen es para Linux amd64. Ejecuta los pasos desde `stacks/music/`.

1. Crea el entorno privado con `install -m 600 .env.example .env`.
   - Usa `MUSIC_RUNTIME_DIR` para bases, claves y caché en el SSD, fuera del repositorio. La música se guarda por defecto en su subcarpeta `music`.
   - Para separar la música, prepara `MUSIC_DIR` en el HDD y añade [compose.hdd.yaml](compose.hdd.yaml) al final de `COMPOSE_FILE`, después de Authentik si lo usas. Mantén juntos `.store`, `shared` y los directorios de cada cuenta. Requiem escribe y Navidrome solo lee ese árbol. Sigue la [guía de montaje y arranque](../../docs/discos.md).
   - Ajusta `MUSIC_UID` y `MUSIC_GID` a la cuenta sin privilegios propietaria de los datos.
2. Define `MUSIC_PUBLIC_ORIGIN`, `MUSIC_BIND` y `MUSIC_PORT` según el [procedimiento de DNS privado y Caddy](../../docs/tailscale.md).
3. Si quieres entrar con [Authentik](#authentik), añade `compose.authentik.yaml` a `COMPOSE_FILE`.
4. Arranca:

   ```sh
   docker compose config --quiet
   docker compose pull
   docker compose up -d --wait
   ```

   En el primer arranque, el servicio `init` crea las carpetas y las claves técnicas dentro del runtime. No reemplaza nada que ya exista.
5. Abre el origen HTTPS y crea enseguida la **cuenta de administrador**. Mientras no exista, cualquiera que llegue al servidor puede crearla. Las demás cuentas se crean desde **Más → Ajustes y cuenta → Cuentas**. Cada cuenta tiene su biblioteca privada.

`config/sources.json` es opcional: es el catálogo de fuentes externas, y tienes un ejemplo en `config/sources.example.json`.

## Authentik

Rellena `MUSIC_OIDC_ISSUER`, `MUSIC_OIDC_CLIENT_ID` y, si quieres limitarlo a un grupo, `MUSIC_OIDC_GROUP`. Guarda el secreto del cliente en `secrets/oidc-client-secret`, con permisos 600 y como propietario `MUSIC_UID`.

Si activas esta variante, define las tres variables de red en `.env`. Elige una subred libre que no se solape con otras redes. En la red `library`, Requiem usa la IP fija `MUSIC_PROXY_IP`. El resto de contenedores toman sus IP de `MUSIC_LIBRARY_IP_RANGE`, que debe quedar dentro de `MUSIC_LIBRARY_SUBNET` y no incluir esa IP fija.

Una identidad de Authentik solo entra si está enlazada a una cuenta. Crea primero la cuenta desde el panel y enlázala una vez:

```sh
docker compose stop music
docker compose run --rm music bind-oidc USUARIO ID_DE_NAVIDROME UUID_DE_AUTHENTIK
docker compose start music
```

- El UUID está en la ficha del usuario en Authentik.
- El ID de Navidrome aparece como `userId` en `/api/me` cuando esa persona entra con su contraseña.
- El comando pide la contraseña de esa cuenta.

[Configuración completa de Authentik](https://github.com/davalonie/requiem/blob/v1.0.0-rc.2/docs/authentik.md)

## Actualizar

Para una versión nueva de Requiem, sustituye los `compose*.yaml` por los de su release y fija en `versions.lock` y en `compose.yaml` la versión, el digest de la imagen y el commit. En la VM:

```sh
git pull --ff-only
docker compose pull
docker compose up -d --wait
```

Antes de actualizar, detén Requiem y copia la carpeta `data` del runtime: una versión anterior no vuelve a abrir una base de datos ya migrada.

El paso de la 0.9.1 a la 1.0 cambia de base de datos y tiene su propio procedimiento, con vuelta atrás: [de 0.X a 1.0](https://github.com/davalonie/requiem/blob/v1.0.0-rc.2/docs/installation.md#from-0x-to-10). La 1.0 solo lee la carpeta `music-app` de la 0.9.1.

## Copias

Para crear una copia manual, sigue estos pasos.

1. Si usas la unidad del HDD, detén el proyecto con `systemctl stop homelab-music.service`. En una instalación sin la unidad usa `docker compose stop`.
2. Copia el estado local de `MUSIC_RUNTIME_DIR` y conserva las claves de cifrado. Si quieres incluir las canciones, copia el árbol musical completo, también cuando `MUSIC_DIR` esté en otro disco. Usa `cp -a` o `rsync -aH` para conservar los enlaces duros. Si excluyes las canciones tendrás que recuperar los archivos por separado.
3. Guarda también `.env` y `secrets/`.

Vuelve a arrancar con `systemctl start homelab-music.service` o, en una instalación sin la unidad, con `docker compose up -d --wait`.
