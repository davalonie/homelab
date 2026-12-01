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

## Paquetes de LaTeX

La imagen del homelab instala `babel-spanish` y `hyphen-spanish` y regenera el formato de pdfLaTeX para cargar los patrones de separación silábica. Incluye `needspace` para reservar espacio antes de un bloque, además de `float`, `caption`, `listings` y `xcolor`. [Dockerfile del compilador](texlive/Dockerfile)

La imagen también incluye `booktabs` y `colortbl` para tablas, `multitoc` para índices a dos columnas y `pgf` para diagramas TikZ. Para proyectos con BibTeX clásico, sube el archivo `.bib` junto con los `.tex` y las figuras, conservando sus rutas. Al recompilar con pdfLaTeX, `latexmk` ejecuta BibTeX y las pasadas necesarias para resolver las citas. El estilo `alpha` viene con BibTeX.

Compose construye la imagen de Overleaf al ejecutar `docker compose up -d`. Docker reutiliza la capa de TeX Live cuando la imagen base y las instrucciones siguen siendo las mismas. Cada contenedor nuevo incluye los paquetes de esa imagen. Una instalación manual con `docker compose exec` dura hasta que se elimina ese contenedor, porque TeX Live está en `/usr/local/texlive`. Los datos de los proyectos se guardan por separado en los directorios persistentes de Overleaf y MongoDB.

Para añadir otro paquete, inclúyelo en la línea `tlmgr install` del Dockerfile. Para aplicar el cambio a una instalación en marcha, ejecuta `docker compose up -d --build --no-deps --wait sharelatex` desde `stacks/overleaf/` y vuelve a compilar el proyecto. [TeX Live en Overleaf CE](https://docs.overleaf.com/on-premises/installation/upgrading-tex-live)

## Copia y recuperación

Detén los tres servicios con `docker compose stop`. Copia a otro disco `.env` y todo `OVERLEAF_DATA_DIR`, incluidos `overleaf/` (archivos e historial), `mongo/` (usuarios y proyectos) y `redis/` (estado persistente de edición). Conserva propietarios y permisos. Vuelve a arrancar con `docker compose up -d --wait`.

Para verificar la recuperación, restaura el mismo conjunto en un directorio vacío, usa las mismas imágenes y conserva el nombre interno `mongo` del miembro de la réplica. Abre un proyecto existente, comprueba su historial y recompila el PDF.
