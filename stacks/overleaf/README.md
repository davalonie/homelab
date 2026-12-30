# Overleaf Extended Community Edition (CE+)

El stack usa la imagen de `yu-i-i/overleaf-cep`, MongoDB con un conjunto de réplicas de un miembro y Redis con persistencia. La web escucha en `127.0.0.1:8082`. Esta configuración está pensada para los usuarios de confianza del homelab. La compilación LaTeX se ejecuta dentro del contenedor de Overleaf. [Edición e imagen CE+](https://github.com/yu-i-i/overleaf-cep/wiki/Extended-CE:-Installation) · [Aislamiento de compilaciones](https://github.com/yu-i-i/overleaf-cep/wiki/Extended-CE:-Sandboxed-Compiles)

## Primer arranque

Desde `stacks/overleaf/` en la VM Debian, prepara el archivo privado con `test -e .env || install -m 600 .env.example .env`. En la primera instalación, genera un secreto con `openssl rand -base64 32` y guárdalo en `OVERLEAF_INVITE_TOKEN_SECRET`. Se utiliza para los enlaces de invitación. MongoDB 8 necesita que la VM x86 exponga AVX. El tipo de CPU `host` de Proxmox permite usar las instrucciones del miniPC.

```bash
docker compose config --quiet
docker compose up -d --wait
curl -fsS http://127.0.0.1:8082/status
```

MongoDB inicializa el conjunto `overleaf` al arrancar con un directorio vacío. La aplicación espera a que MongoDB sea primario y Redis esté disponible. Abre el túnel `ssh -N -L 8082:127.0.0.1:8082 usuario@vm` y entra en `http://localhost:8082/launchpad` para crear el primer administrador. Inicia sesión, crea un proyecto en blanco y compílalo hasta obtener el PDF. El autorregistro está cerrado.

Cuando publiques el servicio por HTTPS, ajusta `OVERLEAF_SITE_URL` al origen definitivo y añade `OVERLEAF_SECURE_COOKIE=true` a `.env`. En la prueba HTTP local deja esa variable sin definir.

## TeX Live completo

El [Dockerfile](texlive/Dockerfile) actualiza `tlmgr` y los paquetes existentes e instala `scheme-full` en la distribución de TeX Live incluida en Overleaf CE+. Registra los ejecutables y regenera el formato de pdfLaTeX para cargar los patrones de silabeo. Los paquetes forman parte de la imagen y se conservan al recrear el contenedor. [Guía de TeX Live para Overleaf CE](https://docs.overleaf.com/on-premises/installation/upgrading-tex-live)

El esquema completo cubre los paquetes de TeX Live. Una plantilla puede requerir además archivos propios, fuentes externas o programas del sistema. Sube al proyecto los archivos `.cls`, `.sty` y `.bib` específicos de la plantilla y selecciona el motor de compilación adecuado.

### Actualizar una instalación existente

En el servidor con Docker, comprueba el espacio libre en el disco de Docker y que dispones de una [copia recuperable](#copia-y-recuperación). La primera construcción descarga miles de paquetes y necesita varios GB. Overleaf sigue disponible durante la construcción. El cambio de contenedor interrumpe brevemente la web y las compilaciones en curso.

Desde `stacks/overleaf/` del clon existente, con su `.env` y los tres servicios en marcha, ejecuta este bloque. Se guarda una etiqueta local para volver a la imagen anterior. Si falla la construcción, el bloque se detiene antes de sustituir el contenedor.

```bash
(
  set -e
  git pull --ff-only
  docker compose config --quiet
  anterior=$(docker compose ps -q sharelatex)
  imagen=$(docker inspect --format '{{.Image}}' "$anterior")
  docker image tag "$imagen" overleaf-sharelatex:antes-texlive
  docker compose build sharelatex
  docker compose up -d --no-deps --no-build --pull never --wait sharelatex
)
```

MongoDB y Redis siguen en ejecución. Se mantienen los directorios de datos y el secreto de invitaciones. Para verificar la actualización, ejecuta los comandos siguientes y recompila un proyecto desde el editor.

```bash
docker compose ps
docker compose exec -T sharelatex tlmgr info --only-installed scheme-full
docker compose exec -T sharelatex kpsewhich biblatex.sty
```

Si necesitas volver a la imagen anterior, usa la etiqueta guardada. El nombre `overleaf-sharelatex` corresponde al nombre de proyecto predeterminado del [Compose](compose.yaml).

```bash
docker image tag overleaf-sharelatex:antes-texlive overleaf-sharelatex:latest &&
  docker compose up -d --no-deps --no-build --pull never --force-recreate --wait sharelatex
```

La reversión afecta a la imagen local. Antes de volver a construir, revisa el Dockerfile, ya que el servicio usa `pull_policy: build`.

## Sincronización con GitHub

CE+ incluye el módulo, que está desactivado por defecto. Crea una OAuth App en GitHub, en **Settings → Developer settings → OAuth Apps**, con la dirección pública de Overleaf como **Homepage URL** y `OVERLEAF_SITE_URL/user/github-sync/oauth2/callback` como **Authorization callback URL**. Basta con que tu navegador llegue a esa dirección, así que sirve un dominio privado. [Guía de CE+](https://github.com/yu-i-i/overleaf-cep/wiki/Extended-CE:-Git-Synchronization)

En `.env`, escribe `GITHUB_SYNC_ENABLED=true` y los dos valores de la aplicación. Aplica el cambio con `docker compose up -d --no-deps --no-build --wait sharelatex` y conecta tu cuenta en **Account Settings**.

La sincronización es manual, desde cada proyecto. El permiso que pide alcanza a todos tus repositorios, también los privados, y se retira en GitHub, en **Settings → Applications**. Overleaf guarda el acceso cifrado en MongoDB y la clave en `overleaf/data/.token-cipher.json`, que debe entrar en la copia. No admite Git LFS ni submódulos.

## Copia y recuperación

Detén los tres servicios con `docker compose stop`. Copia a otro disco `.env` y todo `OVERLEAF_DATA_DIR`, incluidos `overleaf/` (archivos e historial), `mongo/` (usuarios y proyectos) y `redis/` (estado persistente de edición). Conserva propietarios y permisos. Vuelve a arrancar con `docker compose up -d --wait`.

Para verificar la recuperación, restaura el mismo conjunto en un directorio vacío, usa las mismas imágenes y conserva el nombre interno `mongo` del miembro de la réplica. Abre un proyecto existente, comprueba su historial y recompila el PDF.
