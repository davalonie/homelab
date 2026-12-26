# Métricas de servicios y eventos de Caddy, RustDesk y Nginx

## Navegación

En **06 · Red** están DNS, Proxy inverso y VPN. Desde **Explorar** se accede a todas las vistas. En **08 · RustDesk y RD Panel** se abren 08b, 08c, 08d y 14 conservando el periodo. Las tres vistas de multimedia se enlazan entre sí. Las curvas de peticiones y errores de 06c abren 14 con el servicio y el periodo seleccionados.

| Vista | Qué mide | Cómo interpretarla |
| --- | --- | --- |
| 06c · Proxy inverso | Respuestas por servicio y familia, tasas a cinco minutos, tráfico, primer byte y duración completa, certificados de Kuma | Se cuenta una sola capa HTTP de Caddy. La media, p95 y p99 de primer byte usan el histograma de inicio de respuesta. El último corte finito es 10 s. La duración completa separa 101 y 206 de las demás respuestas. La clasificación solo incluye servicios con respuestas 4xx o 5xx. Un 5xx puede venir del servicio de destino. |
| 06d · VPN | Tailscale, pares visibles, rutas, avisos, descartes, bits/s directos y por relé | El router solo ve el tráfico que lo atraviesa. La experiencia entre otros pares requiere medición en los clientes. |
| 08b · Seguridad de RustDesk | Autenticación del panel, auditoría, paquetes, avisos y eventos | La presencia de un visitante en el formulario de acceso no acredita un intento de inicio de sesión. Las auditorías dependen del envío de los clientes. |
| 08c · Nginx | HTTP y HTTPS, clases de respuesta, tiempos de cabecera y petición, bits/s, recortes y eventos | Incluye los servidores virtuales que heredan el registro. Las conexiones nativas de RustDesk se observan en 08b. |
| 08d · Registro de actividad | Accesos, administración, motor, Nginx y episodios del cortafuegos | Los filtros afectan a los seis contadores y al listado. Las entradas agrupadas representan una ronda de recogida. |
| 11 · Multimedia | Catálogo de Jellyfin y Navidrome, lectura, CPU y RAM de los tres servicios, monitores de Kuma | Los recuentos proceden de SQLite. La lectura de Requiem comprueba HTTP. Las sesiones de reproducción requieren una fuente autorizada adicional. |
| 11b · Gestión multimedia | Solicitudes de Seerr, colas, alertas y faltantes de Radarr y Sonarr, estados de Prowlarr y subtítulos pendientes de Bazarr | Los avisos y errores de cola son indicadores binarios. Los estados de indexadores cuentan las entradas que devuelve la API. |
| 11c · Descargas | Estado y red compartida de Gluetun, reanudaciones persistidas, acceso a la API de qBittorrent, FlareSolverr y contadores de Docker | La red compartida por sí sola no acredita la salida por VPN. Las reanudaciones incluyen elementos detenidos. El tráfico y la E/S corresponden al contenedor entero. |
| 12 · Aplicaciones | Immich, Overleaf y Vaultwarden. PostgreSQL, MongoDB, Redis y Valkey se observan junto a su aplicación | Los recuentos excluyen nombres y contenido. Las conexiones incluyen al lector. Cada caché se identifica por su proyecto. |
| 13 · Identidad y seguridad | Accesos y fallos en 24 horas, cola, workers, tiempo HTTP y PostgreSQL de Authentik | Ventana móvil sobre eventos conservados. No se exportan identidades ni se infiere que todas las aplicaciones usen SSO. |
| 14 · Logs y diagnóstico | Reglas pendientes y activas, recogida por trabajo y eventos resumidos de Caddy, RustDesk y Nginx | El filtro de servicio afecta al registro. Un incremento representa un intervalo con actividad de esa clase, aunque haya varias operaciones en ese minuto. Prometheus conserva las cifras. |

El estado del lector describe la última lectura. Un fallo marca cero y retira los valores de la fuente afectada. Las vistas descartan lecturas de 150 s o más. Un monitor sin muestras en Kuma puede estar pausado o ausente. Comprobarlo en 09 antes de interpretar una caída. El tiempo de lectura de la VM incluye las consultas locales, también a las bases.

Las comprobaciones de la VM se ejecutan cada minuto. El directorio privado de estado `homelab-resumen` activa la reutilización de las cifras de Jellyfin, Navidrome, Immich, Vaultwarden y MongoDB durante cinco rondas. La marca de recogida indica la entrega del emisor. Los datos de esas consultas pueden tener hasta cinco minutos adicionales de antigüedad. MongoDB usa una ventana de 12 minutos para calcular operaciones por segundo. Un error al renovar un resumen invalida esa lectura y se reintenta al minuto siguiente.

## RustDesk y Nginx

El [lector de seguridad](../colectores/envio/seguridad.py) aprovecha la consulta de RD Panel del emisor existente. El receptor calcula los cambios por minuto y conserva un estado separado del de Docker. Los fallos de lectura y recuperaciones se registran al cambiar de estado. La continuidad del lector se consulta en Prometheus. En 08b las entradas TCP y UDP y los descartes se expresan en paquetes por minuto, calculados como 60 veces la tasa media de los últimos cinco minutos. Las alertas conservan los umbrales en paquetes por segundo. El contador final de descartes incluye tráfico ajeno al servicio y no permite identificar por sí solo el motivo.

### Cómo interpretar 08b

- **Avisos del motor** cuenta avisos y errores que llevan la marca horaria del contenedor. El lector usa una configuración temporal vacía de Docker para mantener el aislamiento de systemd. Los mensajes de la herramienta de consulta quedan fuera del recuento. Las sondas informativas tienen una serie independiente. Los datos anteriores a la corrección del 19 de diciembre pueden incluir un falso aviso por minuto.
- **Auditoría administrativa** separa el número de acciones en las últimas 24 horas, la antigüedad de la última acción y el total conservado. Las barras agrupan las filas existentes en ocho categorías. Las curvas muestran el total móvil de 24 horas en cada lectura, con las horas de RD Panel convertidas desde milisegundos. Una limpieza puede reducir esos totales. No se reconstruyen curvas anteriores al alta.
- **Eventos destacados** muestra los últimos 25 avisos, errores, cambios administrativos y recuperaciones. Los resúmenes del formato anterior siguen disponibles en 14 salvo las señales rutinarias de lectura y descarte.

### Cómo investigar en 08d

En 08b, 08c, 08d y 14, Grafana muestra **INFO** en azul, **AVISO** en naranja y **ERROR**, **ALTO** y **CRÍTICO** en rojo. Las etiquetas se colorean al presentar la consulta. El filtro de gravedad conserva los valores originales de Loki.

Seleccionar un intervalo de hasta 72 h y filtrar por componente, gravedad, categoría, resultado, alias de origen o texto. La vista abre seis horas por defecto. Los contadores cubren todo el periodo seleccionado y el listado muestra las 250 entradas más recientes. Para investigar un intento sin iniciar sesión, elegir **hbbs** y **Rechazado**. Una denegación sin token solo se clasifica así cuando el motor indica ese motivo. Los fallos de credenciales del panel tienen su propia categoría de acceso.

#### Cómo distinguir un fallo de acceso de una respuesta HTTP

- **Fallos · RD Panel** cuenta los rechazos y límites de la categoría Acceso que constan en la auditoría. **Rechazos · hbbs** cuenta denegaciones del servidor de identificación. Los códigos `no_password`, `unknown_user`, `bad_credentials` e `invalid_key` permiten distinguir los motivos al desplegar una entrada de la vista privada.
- **HTTP 401 · Nginx** cuenta las respuestas que aparecen junto a los demás eventos en orden cronológico inverso. Al abrir la página sin sesión, varias consultas GET pueden recibir 401. El envío del formulario puede añadir un POST con 401 y un único fallo en RD Panel. Así, tres consultas GET y un envío rechazado pueden generar cuatro respuestas 401 y un intento fallido. **Eventos** cuenta las cinco entradas. Para investigar conserva todas las gravedades, pues las tres consultas GET conocidas se clasifican como informativas.
- El orden de la ronda se extrae durante la consulta para distinguir mensajes iguales con la misma marca temporal. En Nginx solo se clasifican operaciones de un catálogo fijo. Los 401 sin operación conocida conservan el aviso genérico.
- Se distinguen HTTP 500, 502, 503 y 504. En rondas con un 502 del nuevo formato, el lector contrasta localmente hasta 64 KiB de `error.log`. Solo identifica una conexión rechazada por RD Panel cuando coinciden conexión, dirección, instante y el diagnóstico de Nginx para ese destino. Del error solo conserva la frase técnica reconocida. El resto de los 502 mantiene el mensaje genérico.

#### Cómo interpretar una ráfaga de Nginx

En **08c** los recuentos de cinco minutos se calculan restando los contadores de seis muestras consecutivas que delimitan cinco intervalos. Se comprueba que las lecturas sean distintas, cubran 300 s con una tolerancia de 5 s y no haya reinicios de contador. Si falta continuidad se deja un hueco. Los tiempos medios y el tráfico conservan sus tasas. La hora de la gráfica corresponde al final de la ventana.

La gráfica **Respuestas 2xx por tipo · 5 min** de **08c** cuenta todo el tráfico de Nginx. Cada respuesta satisfactoria pertenece a un solo grupo.

| Grupo | Criterio |
| --- | --- |
| API | Ruta normalizada `/api` o bajo `/api/`, sea cual sea el tipo de contenido |
| HTML | Páginas `text/html`, incluida la página inicial que puede servir la interfaz en varias rutas |
| Estáticos | JavaScript, CSS, WebAssembly, imágenes, fuentes, audio y vídeo |
| Otros | Contenido restante, sin tipo reconocido o leído en el formato anterior |

Los cuatro recuentos deben sumar el total 2xx de la misma ventana. Un 2xx de la API puede ser una consulta pública o una respuesta sin contenido. Para comprobar un acceso, contrasta los eventos de autenticación y la auditoría de RD Panel. La gráfica necesita seis muestras desde la activación. Los intervalos anteriores quedan sin datos.

En **08d** el aviso general se activa a partir de diez respuestas 404 en una ronda. Si está activo el detalle privado, el [lector](../colectores/envio/original.py) compara las cifras por segundo y estado con los últimos 512 KiB del registro de acceso. Solo cuando cuadran muestra una fila por IP que alcance diez 404. La duración es la diferencia entre el primer y el último segundo de actividad de ese origen en la ronda. Las rutas se cuentan sin los parámetros. El receptor recibe cifras y una indicación de rutas sensibles, sin las rutas solicitadas. Las IP se mantienen fuera de las etiquetas y de Prometheus.

Cuando la ráfaga incluye respuestas 2xx, **08d** desglosa las de esa IP durante la ronda, que puede ser más corta que la ventana de **08c**. Por ejemplo, `2xx 12 · 404 14 · 401 1 · 2xx por tipo · API 0 · HTML 2 · estáticos 10 · otros 0`. La correlación usa segundo y estado HTTP. Si varios orígenes comparten ambos y reciben tipos diferentes, se conserva el resumen sin el desglose. La ausencia del desglose no equivale a cero respuestas de API.

- **Ráfaga HTTP 404** puede corresponder a una aplicación que repite la petición de un recurso ausente.
- **Posible escaneo automatizado** exige al menos diez rutas distintas con 404 y que la actividad dure como máximo diez segundos o incluya solicitudes de archivos de entorno o de control de versiones. El aviso es orientativo. Una IP puede representar varios clientes y un 200 puede ser la página de inicio.
- Si faltan datos, la ronda es demasiado antigua, no hay una IP que alcance el umbral o se supera el presupuesto del lote, queda el aviso agregado. Las rondas son independientes. Los 401 se incluyen en el desglose y conservan su propia entrada en el listado. La cifra de eventos de 08d cuenta entradas de registro. Para contar peticiones utiliza 08c.

#### Límites de la recogida

- [El emisor](../colectores/envio/detalle.py) lee las nuevas filas de acceso y administración mediante cursores locales. El primer ciclo establece el punto de partida. Las horas de RD Panel, Docker y Nginx se conservan en milisegundos. El relay registra inicios y cierres emparejados, excluidas las sondas reconocidas. El registro de relay no cubre las conexiones directas.
- El alias de origen se calcula localmente mediante HMAC de la dirección observada con una clave privada. Se conserva en el texto y se extrae durante la consulta. Un proxy puede agrupar clientes. Cuando falta la dirección, se omite el alias. Por defecto, el registro numérico de Nginx y el flujo de actividad solo transmiten cifras, códigos del [catálogo de eventos](../colectores/envio/actividad.py), horas y alias válidos. El detalle opcional añade la dirección observada y [fragmentos técnicos permitidos](../colectores/envio/original.py). Se excluyen usuarios, tokens, parámetros, destinos y rutas ajenas al catálogo.
- Cada ronda admite hasta 96 eventos individuales, con aviso de recorte si faltan entradas. El emisor puede repetir la ronda previa dentro del límite de 16 KiB. El receptor recuerda la última marca procesada. Una interrupción prolongada puede producir huecos. Los cambios de contadores de auditoría, rechazos de API y ráfagas HTTP se fechan en la ronda. Nginx conserva cada 401, 403, 429 y 5xx y agrupa los 404 a partir de diez por ronda. Caddy registra incrementos de 4xx a partir de diez por ronda y cada ronda con errores o 5xx.
- Los descartes se normalizan a paquetes por minuto entre lecturas consecutivas de 45 a 90 segundos. Se usa la media de hasta 60 rondas normales y se congela durante un incidente. El aviso exige al menos 15 paquetes/min y tres veces la media en dos rondas consecutivas. El nivel alto comienza con 50 y el crítico con 200 en una sola ronda. Se registra cada cambio de nivel y la recuperación tras cinco rondas normales consecutivas. Un reinicio o un hueco rompe la racha. Estos límites afectan al registro. Las gráficas y reglas de Prometheus conservan todos los contadores.

#### Si hay intentos en 08b y falta actividad en 08d

1. Comprueba el intervalo que arrastra el enlace y elige **Componente → Panel**. La curva de autenticación refleja un incremento de contadores en cinco minutos. El registro usa la hora de cada intento. Espera al siguiente envío por minuto y actualiza la vista.
2. Contrasta los últimos accesos de la auditoría con el cursor local y la hora del último lote. Si los archivos del receptor ya han crecido, comprueba los lectores de Alloy y las posiciones guardadas. Una métrica de recogida correcta por sí sola no acredita la entrega a Loki.
3. En las cuatro fuentes se usa [descubrimiento de archivos de Alloy](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.file/#file_match) cada diez segundos, con rutas exactas. Esto permite arrancar antes del primer evento y detectar el fichero nuevo tras la rotación. Si hay un hueco, conserva también el archivo anterior. Los eventos de más de diez minutos se descartan en la lectura ordinaria. Para recuperar un hueco, coteja marca, etiquetas y mensaje con Loki y recupera solo entradas válidas ausentes, sin alterar los cursores.

### Detalle opcional con IP y país

En el despliegue privado, **08d** consulta el flujo `rd_actividad` de Loki con la etiqueta fija `formato="original"`. Despliega la entrada para ver el código de motivo, la categoría y el resultado. Puedes combinar **IP o alias** con **País** y **Buscar**. Por ejemplo, `MUST_LOGIN_no_token` identifica un rechazo explícito de hbbs por ausencia de token. Una sola entrada se muestra aunque no dispare ninguna alerta. Por sí sola no identifica un escaneo. Los contadores se refieren a eventos. Nginx y el panel pueden registrar la misma petición.

Para leer el detalle, abre **08d → Actividad → fila del evento → Parsed fields → mensaje_original**. El campo también se puede localizar con **Buscar** en la vista, por ejemplo con `invalid key` o `Connection refused`. Las entradas permanecen juntas en orden cronológico inverso.

- **Nginx** conserva método, ruta permitida, protocolo, estado y tamaño de respuesta. El lector compara dirección, segundo, estado y operación conocida con los últimos 128 KiB de `access.log` cuando hay incidencias. Si quedan fragmentos distintos para una misma petición, omite el texto. El 401 de `GET /api/v1/admin/auth/me` se muestra como **INFO** porque comprueba si hay sesión. Un 401 de `POST /api/v1/admin/auth/login` se muestra como **AVISO**. Para un 502 con rechazo confirmado se muestra el diagnóstico de `error.log`.
- **hbbs, hbbr y Panel** conservan la parte reconocida del mensaje y ocultan identificadores y destinos. Los accesos y la administración proceden de tablas de RD Panel. El campo muestra el resultado y motivo de acceso o la acción administrativa disponible.
- **Sin línea individual** identifica un evento calculado a partir de contadores. **Texto no disponible o de formato no reconocido** indica que falta el fragmento o no se pudo validar. Para consultar la línea íntegra hay que acudir al registro local del servicio a la hora del evento. El mensaje se extrae al consultar, sin añadir etiquetas por cada error.

- El dato es la IP observada por cada servicio. Una VPN, un proxy o una NAT pueden agrupar a varios usuarios. La anotación «IP correlacionada con Nginx» indica una coincidencia histórica por segundo, operación y respuesta. El alias histórico sigue siendo el del origen que vio el servicio. Los resúmenes sin dirección no reciben una IP inventada.
- **Usuarios · RD Panel** y **Acciones · RD Panel** abren la auditoría bajo sus permisos administrativos. Busca por la hora del suceso. El nombre del usuario permanece allí. Los enlaces no pasan filtros de Grafana.
- [IPtoASN](https://iptoasn.com/) aporta el país aproximado de la red. El receptor consulta un índice local IPv4 e IPv6 sin enviar direcciones a terceros. `LOCAL` identifica direcciones privadas y `-` un dato ausente. El índice se actualiza manualmente y los cambios solo afectan a eventos posteriores.
- El flujo habitual `rustdesk` continúa con alias en 08b, 08c y 14. Las IP del detalle se extraen al consultar y nunca se usan como etiquetas de ingesta ni de Prometheus. La retención configurada en Loki es de 72 h. Los registros locales de Nginx y RD Panel tienen sus propias políticas. Evita compartir capturas o enlaces con filtros sensibles.
- **Control de acceso.** Activa el detalle solo si todas las personas con acceso a Loki están autorizadas a consultar IP. Revisa los [permisos de la fuente](https://grafana.com/docs/grafana/latest/administration/data-source-management/) antes de añadir usuarios. Ocultar 08d no restringe las consultas a Loki.

#### Activación y mantenimiento

1. Prepara la [confianza en los proxies de RD Panel](../../rustdesk/rdpanel/README.md#ip-de-origen-en-la-auditoría). Para añadir IP a las respuestas 401, 403, 429 y 5xx de Nginx usa [la variante de investigación](../colectores/envio/nginx-investigacion.conf) en lugar del registro numérico habitual. Comprueba permisos y rotación. Ejecuta `nginx -t` antes de recargar. El lector admite los formatos previos de siete u ocho campos y el actual de diez. En las dos plantillas, el noveno campo distingue el tipo de respuesta 2xx. La variante de investigación mantiene los códigos de operación para 401. La variante numérica deja guiones en los campos de dirección y conexión.

   Para actualizar, instala primero el contrato de `aplicaciones.py`, el validador de `original.py` y el filtro de Alloy en el receptor. El receptor admite el conjunto anterior y el ampliado completo. Actualiza después `aplicaciones.py`, `seguridad.py`, `detalle.py` y `original.py` en el emisor antes de recargar la plantilla de Nginx. Conserva los contadores y el cursor del lector. Regenera las vistas de Nginx y actividad. Comprueba el incremento de cuatro muestras y la primera ventana completa. Para volver a la versión anterior, restaura primero el emisor con el temporizador en pausa, retira solo los cuatro campos `c2_*` del objeto `total` de su estado de Nginx y reanuda el temporizador. Espera dos rondas antes de restaurar el receptor y las vistas.

   Para probar ambas plantillas en un socket Unix temporal, ejecuta `python3 -B -m unittest discover -s tests -p test_nginx.py` desde la carpeta de observabilidad. Si Nginx está fuera de PATH, indica su ejecutable en `NGINX_BIN`.
2. En un directorio privado, descarga las tablas y genera el índice desde la carpeta de observabilidad. Repite al actualizar. La preparación valida el formato y el orden de los rangos antes de sustituir el fichero.

```bash
umask 077
priv=${DIRECTORIO_PRIVADO:?}
for v in 4 6; do
  curl -fsS "https://iptoasn.com/data/ip2country-v$v.tsv.gz" -o "$priv/v$v.gz" || exit 1
done
python3 -B colectores/envio/paises.py "$priv/v4.gz" "$priv/v6.gz" "$priv/paises.bin"
```

3. Instala `original.py` junto a `actividad.py` en el emisor y en el receptor. Añade `paises.py` en el receptor. Instala el índice como `/var/lib/homelab-lotes/paises.bin` con modo 0600 para el usuario del receptor. Actualiza el receptor y Alloy antes del emisor. Activa los ficheros de marca vacíos `/var/lib/homelab-lotes/investigar` en el centro y `/var/lib/homelab-seguridad/investigar` en RustDesk. Restringe a root la modificación de las marcas. El fichero de tránsito `investigacion.log` rota al cambiar la hora o alcanzar 512 KiB, con una copia anterior. El emisor conserva la última ronda para reintentar el envío. Si falta espacio en el lote se descarta primero la repetición, después el texto y finalmente la IP.
4. Antes de publicar, recupera los eventos previos de `rd_detalle` o `rd_actividad` sin etiqueta de formato que aún estén dentro de la retención. Coteja su hora, servicio, orden y motivo con las fuentes. Conserva los originales y añade solo las entradas ausentes en `rd_actividad` con `formato="original"` y el campo `mensaje_original` validado. Si falta el texto, usa el valor de ausencia del catálogo. Comprueba que se mantienen los recuentos. Genera en privado con `RD_INVESTIGAR=1 RD_PANEL_URL=https://panel.example python3 -B colectores/vistas_servicios.py "$DIRECTORIO_PRIVADO"`. Sustituye el origen HTTPS de ejemplo o deja fuera la variable de los enlaces. Publica solo `registro-rd.json`. Comprueba los recuentos, los filtros y el siguiente acceso real. La variante sin marcas y sin variables mantiene el flujo con alias.
5. Para volver al flujo habitual, restaura la vista previa y el registro numérico simple, retira primero la marca del emisor y después la del receptor. Comprueba dos rondas y los alias. El detalle ya ingerido queda sujeto a la retención de Loki.

### Permisos del registro de Nginx

Antes de activar cualquiera de los dos formatos, prepara el archivo con los mismos permisos que utiliza la rotación de Nginx. En Debian con trabajadores `www-data`, grupo de lectura `adm` y `create 0640 www-data adm` en `/etc/logrotate.d/nginx`, ejecuta como root lo siguiente. El comando de creación se usa solo si el archivo falta para conservar el contenido y el cursor del lector.

```bash
set -eu
registro=/var/log/nginx/homelab.log
test ! -L "$registro"
if test -e "$registro"; then
    test -f "$registro"
    chown www-data:adm "$registro"
    chmod 0640 "$registro"
else
    install -o www-data -g adm -m 0640 /dev/null "$registro"
fi
logrotate --debug /etc/logrotate.d/nginx
```

El servicio tiene `SupplementaryGroups=adm` y capacidades limitadas. Si el primer archivo se crea como `root:root` con modo `0600`, Nginx puede cambiar el propietario al reabrir los registros y dejar al emisor sin lectura antes de la primera rotación de ese archivo. La regla de Debian ya crea los archivos siguientes con el grupo adecuado. Evita añadir una segunda regla sobre la misma ruta.

Tras la instalación, comprueba los permisos antes y después de `invoke-rc.d nginx rotate` en Debian. Esta acción reabre los descriptores sin reiniciar Nginx. Verifica dos rondas de `homelab_app_success{servicio="nginx"}` a 1 y el avance de la marca del archivo de estado. Un lote completo puede llegar aunque falle una fuente. Si se recupera una lectura atrasada, se actualizan los acumulados disponibles y queda un hueco en las series del intervalo.

### Instalación

Para reproducir el despliegue, comprobar los nombres de las métricas y adaptar la configuración de cada origen en privado.

1. En el LXC que ejecuta Nginx con systemd, conservar el registro existente. Incorporar el [registro numérico](../colectores/envio/nginx-numerico.conf) en el mismo contexto HTTP. Validar con `nginx -t`, recargar y verificar ambos registros y su rotación. El fichero adicional omite direcciones, identidades, dominios y rutas. Comprobar la herencia en cada servidor virtual. La lectura continúa en el fichero rotado si conserva el inodo anterior. Solo se procesan hasta 1 MiB por fichero y ronda. El motor local consulta hasta 1 001 líneas y marca recortes al rebasar 1 000 o diez minutos. Los avisos se clasifican por texto. Las sondas de relay se cuentan por separado.
2. Instalar [cortafuegos.py](../colectores/envio/cortafuegos.py) junto al emisor y su [unidad auxiliar](../colectores/envio/homelab-contadores.service). En `/etc/homelab-envio/contadores.json` de root con modo 0600 indicar `tabla` de la familia inet, `cadena`, `tcp` como par de extremos del rango y `udp` como número. Contrastar las cinco reglas con los contadores de la máquina. Solo la unidad auxiliar necesita CAP_NET_ADMIN. Consulta la tabla y deja cinco cifras y su hora en un directorio restringido. No modifica reglas. El lector descarta la lectura si faltan contadores, si son ambiguos o si han pasado 40 s.
3. Activar `seguridad` solo en la pareja del emisor de RustDesk y su entrada del receptor. Instalar el lector y añadir al servicio emisor una unidad complementaria como la siguiente. Sustituir la ruta de ejemplo por el directorio que contiene la base de datos del panel. El directorio y los ficheros deben compartir propietario sin privilegios. El subproceso consulta recuentos y nuevas acciones en modo de lectura. Instalar `actividad.py` y `original.py` en ambos extremos y `detalle.py` junto a `seguridad.py` en RustDesk. Crear una sola vez `/var/lib/homelab-seguridad/origen.key` con 32 bytes aleatorios, propietario root y modo 0600. Mantener la clave local para conservar los alias. Actualizar primero el receptor y Alloy. Verificar los cursores y el estado de actividad tras dos rondas. Adaptar el grupo al del registro de Nginx tras la rotación.

```ini
[Unit]
Wants=homelab-contadores.service
After=homelab-contadores.service

[Service]
StateDirectory=homelab-seguridad
StateDirectoryMode=0700
SupplementaryGroups=adm
BindReadOnlyPaths=/ruta/privada/panel:/run/homelab-panel
```

Las reglas locales avisan de cinco o más rechazos estimados en cinco minutos, de ausencia de lecturas recientes de RD Panel durante cinco minutos y de picos sostenidos de paquetes nativos. Para el pico se exige superar cinco paquetes por segundo y cinco veces la media de la hora anterior, durante tres minutos. Las alertas necesitan contexto. Los descartes pueden afectar a otros servicios. No hay bloqueo automático ni notificaciones externas.

Para una futura prueba de IDS, verificar primero qué interfaz ve ambos flujos. Medir carga y pérdidas en modo pasivo, probar con tráfico sintético en laboratorio y enviar solo recuentos por clase y gravedad. Separar las detecciones del IDS de los fallos de acceso y de las alertas de disponibilidad.

## Preparación

1. Partir del [canal privado](../colectores/envio/README.md) y guardar copias del Compose, las vistas, las reglas y los lectores. Comprobar histórico y presupuesto antes de incorporar series.
2. Instalar [aplicaciones.py](../colectores/envio/aplicaciones.py) junto a lotes.py y [fuentes.py](../colectores/envio/fuentes.py) junto a origen.py en cada emisor nuevo. El receptor solo necesita el contrato. Asignar un certificado a cada origen y asociar la huella al motor en el catálogo privado. Conservar las claves de Docker de Authentik.
3. En Caddy habilitar [métricas por host](https://caddyserver.com/docs/metrics) tras validar el Caddyfile. Mantener la lectura de la API de administración en loopback. Configurar el mapa privado `hosts` entre nombres y alias de PROXY. Verificar el manejador `subroute`, los cortes y el recuento frente al histograma después de actualizar Caddy. No sumar varias capas de manejadores.
4. En la VM definir `proyectos` con los proyectos Compose autorizados. El lector asume los nombres de servicio y destinos de montaje indicados en fuentes.py. Dar acceso de lectura al grupo local de las configuraciones con una unidad complementaria. Conservar el aislamiento del servicio. El lector usa las claves de las API locales sin enviarlas al receptor. Las consultas SQL son de lectura, con plazo local. Para MongoDB se usó PyMongo 4.10.1 y BSON de la distribución en un directorio de dependencias privado del lector. Sin el controlador solo falla esa fuente.
5. Enlazar los ficheros de salida de caddy, vpn y apps desde el directorio privado de textfile. Authentik conserva su fichero. Añadir [apps-local](../colectores/apps-local.yaml) a scrape_configs y montar las [reglas](../propuestas/alertas.yaml) en lectura mediante rule_files. Revisar la regla de inventario cuando cambie el número de fuentes. Validar con promtool y conservar la imagen, retención y volumen. El receptor valida etiquetas y campos con listas cerradas. El segundo trabajo comparte el socket local y tiene su propio límite.
6. Para los eventos usar el [fragmento de Compose](../colectores/eventos/compose.yaml) y la [configuración de Loki](../propuestas/loki.yaml). Instalar los binarios verificados del [laboratorio](centralizacion.md) fuera del repositorio. Preparar directorios persistentes para los dos UID del fragmento y configurar GRUPO_EVENTOS con el grupo del receptor. Crear el directorio eventos bajo su carpeta de datos con propietario y grupo del receptor y modo 2750. Los emisores de Caddy y RustDesk transmiten cifras y, para RustDesk, eventos filtrados por mTLS. El receptor calcula las transiciones y escribe por origen un fichero limitado a unos 512 KiB más una rotación. Un único [Alloy](../colectores/eventos/proxy.alloy) filtra de nuevo la línea, descarta mensajes de más de diez minutos y conserva servicio, nivel, fecha y tipo de evento. Las etiquetas se limitan a aplicación, servicio y nivel. El fichero de tránsito tiene rotación por tamaño independiente de la retención de Loki.
7. Conectar Grafana a su red habitual y a la red interna eventos. Montar la [fuente de Loki](../colectores/eventos/datasource.yaml) en el directorio de provisioning de fuentes de datos. No publicar puertos. Añadir los dos servicios al catálogo del motor central. El límite de memoria es de 320 MiB por proceso. La retención de Loki es de 72 horas. Vigilar el disco por separado, pues el plazo no limita el volumen en bytes.
8. Generar los JSON sobre una copia de las vistas actuales y comprobar los enlaces antes de sustituir la copia activa. El generador escribe once ficheros y amplía los enlaces de Red y RustDesk si existen. Mantiene el inicio de Grafana y sus preferencias.

```bash
python3 -B colectores/vistas_servicios.py "$DIRECTORIO_PRIVADO"
python3 -B tests/test_envio.py
python3 -B tests/test_aplicaciones.py
python3 -B tests/test_actividad.py
bash tests/config.sh
bash tests/logs.sh
```

El ensayo de registros requiere LOKI y ALLOY con las rutas locales de los binarios. Se comprobó el borrado físico del bloque sintético de 96 h y la conservación del de 1 h. Se evaluaron trece reglas sin configurar entregas externas. Los avisos de disponibilidad siguen en Kuma.

## Retirada de una aplicación

Comprueba el destino real del proxy y si el nombre DNS pertenece a una regla compartida. Retira solo la ruta y las variables exclusivas. Valida la configuración antes de recargar Caddy. Comprueba el código del nombre retirado y la disponibilidad de los servicios vecinos.

El emisor y el receptor exigen las mismas claves en cada lote. Para retirar una sonda, coordina el cambio del mapa privado de hosts, el contrato de ambos extremos, el filtro de Alloy y la regla de inventario. El receptor carga el contrato en memoria y necesita reiniciarse al cambiarlo. Comprueba dos rondas completas, la edad de las muestras y las alertas. Conserva los eventos históricos hasta el vencimiento de su retención.

Un intervalo puede generar dos eventos por la misma petición si suben tanto el contador de respuestas 5xx como el de errores del proxy. Para contar respuestas consulta los incrementos de los contadores por servicio. Para investigar el motivo consulta el registro local del proxy sin publicar solicitudes, direcciones ni cabeceras.

## Presupuesto y reversión

El inventario actual reúne 36 fuentes. Se retiraron una sonda de multimedia y una ruta del proxy. El máximo teórico de apps-local es de 351 muestras por ronda con los contadores 2xx. Los eventos antiguos permanecen disponibles durante el plazo normal de retención.

La comprobación anterior con 38 fuentes dio 366 muestras por minuto sobre 416 en apps-local tras incorporar cuatro contadores de respuestas 2xx y 237 sobre 256 en docker-local. El incremento conjunto de 388 muestras por minuto equivale a unos 48–96 MiB de datos comprimidos en 90 días a 1–2 bytes por muestra, antes de índices, series automáticas y registro de escritura. Los últimos bloques previos rondaban 40 MiB/día. Reservando nueve días de compactación y 0,35 GiB de escritura se superaría el objetivo de 4 GiB si se mantuviese ese ritmo. Revisar al cerrar bloques y comparar una semana completa. El límite de tamaño puede reducir el periodo efectivo.

Para revertir solo 08d, restaurar el emisor antes que el receptor, recuperar la configuración de Alloy y las cuatro vistas anteriores de 08, 08b, 08c y 14. Retirar el JSON de 08d y verificar las 26 vistas previas sin borrar históricos.

Para deshacer también la ampliación de RustDesk, recuperar las vistas anteriores de 06c, 08, 12 y 14 y retirar 08b y 08c. Recuperar las unidades, emisores, registro de Nginx, receptor, reglas, configuración de Alloy y filtro de Prometheus anteriores. Validar los servicios, las 24 vistas anteriores y las primeras muestras energéticas. Conservar estados, datos y copias.

Para revertir también la primera fase, restaurar Red y retirar solo las ocho vistas de esta entrega. Devolver Grafana a sus redes y fuentes anteriores. Parar Alloy y Loki conservando sus directorios. Restaurar los catálogos y las definiciones de Prometheus, recargar las reglas y verificar DNS, Docker, SQL y RD Panel. Detener solo los tres emisores nuevos y devolver Authentik a su versión anterior. Restituir la lista de orígenes, el receptor y la configuración previa de Caddy. Mantener las copias privadas y los volúmenes durante todo el proceso.
