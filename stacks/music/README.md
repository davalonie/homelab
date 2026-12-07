# Stack de música

Requiem sirve la web y la API, Navidrome guarda las bibliotecas y Aurral prepara las recomendaciones. Compose solo publica Requiem, en `MUSIC_BIND:MUSIC_PORT`. El móvil entra por el origen HTTPS privado de la instalación.

Los `compose*.yaml` son los de la versión publicada de Requiem que indica `versions.lock`. La única diferencia es que la imagen de Requiem va fijada también por digest. La documentación completa está en el repositorio de Requiem: [instalación](https://github.com/davalonie/requiem/blob/v0.9.1/docs/installation.md), [cuentas y archivos](https://github.com/davalonie/requiem/blob/v0.9.1/docs/access.md) y [Authentik](https://github.com/davalonie/requiem/blob/v0.9.1/docs/authentik.md).

## Instalar

En la VM Debian necesitas Docker Engine y Compose v2. La imagen es para Linux amd64. Ejecuta los pasos desde `stacks/music/`.

1. Crea el entorno privado con `install -m 600 .env.example .env`.
   - Pon en `MUSIC_RUNTIME_DIR` una ruta absoluta en el disco de datos, fuera del repositorio. Ahí van la música, las bases de datos, las claves y la caché. Tiene que estar entera en un mismo sistema de archivos.
   - Ajusta `MUSIC_UID` y `MUSIC_GID` a la cuenta sin privilegios propietaria de los datos.
2. Define `MUSIC_PUBLIC_ORIGIN`, `MUSIC_BIND` y `MUSIC_PORT` según el [procedimiento de DNS privado y Caddy](../../docs/tailscale.md).
3. Elige los overlays en `COMPOSE_FILE`:
   - `compose.metadata.yaml` para [Last.fm](#lastfm).
   - `compose.authentik.yaml` para [Authentik](#authentik).
4. Arranca:

   ```sh
   docker compose config --quiet
   docker compose pull
   docker compose up -d --wait
   ```

   En el primer arranque, el servicio `init` crea las carpetas y las claves técnicas dentro del runtime. No reemplaza nada que ya exista.
5. Abre el origen HTTPS y crea enseguida la **cuenta de administrador**. Mientras no exista, cualquiera que llegue al servidor puede crearla. Las demás cuentas se crean desde **Más → Ajustes y cuenta → Cuentas**. Cada cuenta tiene su biblioteca privada y su cuenta de Aurral.

`config/sources.json` es opcional: es el catálogo de fuentes externas, y tienes un ejemplo en `config/sources.example.json`.

## Last.fm

Crea una cuenta de Last.fm, inicia sesión, registra tu aplicación y copia el campo **API key**. El **shared secret** no hace falta. [Registro de aplicaciones](https://www.last.fm/api/account/create)

Guarda la clave en `secrets/lastfm-api.key`, con permisos 600 y como propietario `MUSIC_UID`. Puedes escribirla sin que se vea en pantalla ni quede en el historial:

```sh
install -d -m 700 secrets
python3 -c 'from getpass import getpass; from pathlib import Path; p=Path("secrets/lastfm-api.key"); p.write_text(getpass("API key de Last.fm: ").strip()+"\n"); p.chmod(0o600)'
```

## Authentik

Rellena `MUSIC_OIDC_ISSUER`, `MUSIC_OIDC_CLIENT_ID` y, si quieres limitarlo a un grupo, `MUSIC_OIDC_GROUP`. Guarda el secreto del cliente en `secrets/oidc-client-secret`, con permisos 600 y como propietario `MUSIC_UID`.

En la red `library`, Requiem usa la IP fija `MUSIC_PROXY_IP`. El resto de contenedores toman sus IP de `MUSIC_LIBRARY_IP_RANGE`, que debe quedar dentro de `MUSIC_LIBRARY_SUBNET` y no incluir esa IP fija.

Una identidad de Authentik solo entra si está enlazada a una cuenta. Crea primero la cuenta desde el panel y enlázala una vez:

```sh
docker compose exec music python -m tools.bind_oidc --subject UUID_DE_AUTHENTIK --user-id ID_DE_NAVIDROME --username usuario
```

- El UUID está en la ficha del usuario en Authentik.
- El ID de Navidrome aparece como `userId` en `/api/me` cuando esa persona entra con su contraseña.
- El comando pide la contraseña de esa cuenta.

[Configuración completa de Authentik](https://github.com/davalonie/requiem/blob/v0.9.1/docs/authentik.md)

## Actualizar

Para una versión nueva de Requiem, sustituye los `compose*.yaml` por los de su release y fija en `versions.lock` y en `compose.yaml` la versión, el digest de la imagen y el commit. En la VM:

```sh
git pull --ff-only
docker compose pull
docker compose up -d --wait
```

Antes de actualizar, copia la carpeta `music-app` del runtime: una versión anterior no vuelve a abrir una base de datos ya migrada.

## Pasar de Armonía a Requiem

La estructura de datos de Requiem 0.9 es nueva y no aprovecha la de Armonía, así que es una instalación desde cero.

1. Detén el stack antiguo **antes** de actualizar el repositorio: `docker compose down`. El proyecto antiguo se llama `music-homelab` y el nuevo `requiem-stack`, así que con los archivos nuevos Compose ya no encontraría los contenedores antiguos.
2. Ejecuta `git pull --ff-only`.
3. En el `.env`:
   - Pon un `MUSIC_RUNTIME_DIR` nuevo. El runtime antiguo se queda intacto como copia.
   - Deja `MUSIC_IMAGE` vacío.
   - Quita `MUSIC_DISCOVERY_QUARANTINE_FILE` y `COMPOSE_PROFILES`.
   - En `COMPOSE_FILE`, quita `compose.phone.local.yaml`.
   - Las demás variables siguen igual.
4. Arranca con `docker compose up -d --wait` y sigue desde el paso 5 de [Instalar](#instalar).

Cuando todo funcione, puedes borrar el runtime antiguo. También sobran los secretos que ya no se usan: Koito, `credential.key`, `integrations.json`, `bootstrap-users.json`, las claves de Aurral y del gateway, y `backup.key`.

## Copias

Por ahora no hay copias automáticas. Para hacer una a mano:

1. Detén el stack con `docker compose stop`.
2. Copia `MUSIC_RUNTIME_DIR` conservando los enlaces duros, con `cp -a` o `rsync -aH`. Sin eso, cada canción guardada por varias personas se copiaría varias veces.
3. Guarda también `.env` y `secrets/`.

Vuelve a arrancar con `docker compose up -d --wait`.
