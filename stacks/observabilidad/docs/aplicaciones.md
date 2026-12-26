# Fases 4–6 · Aplicaciones y datos

Las [vistas en producción](servicios-activos.md) usan los lectores locales del canal privado. Esta página conserva el ensayo previo del adaptador independiente.

[Vista opcional](../opcionales/servicios.json) · [Portátil](capturas/servicios-1366.png) · [Escritorio](capturas/servicios-1920.png) · [QHD](capturas/servicios-2560.png) · [Móvil](capturas/servicios-390.png). Las capturas son de Grafana local con datos sintéticos. Se ha probado la transformación de las fuentes siguientes. No hay un lector nuevo activo en producción.

El [adaptador](../propuestas/servicios.py) lee como máximo 4 MiB por entrada estándar y solo publica números con un alias de servicio fijo. No escucha en red, no recibe claves ni necesita acceso al socket Docker. Cada archivo se reemplaza de forma atómica. Para una entrada vacía, inválida o incompleta en los campos obligatorios, publica solo el intento y la lectura fallida. No reutiliza el valor anterior. Se rechazan respuestas no finitas, marcas de escaneo duplicadas, estados de recarga ajenos a 0 y 1 y campos repetidos de Redis o Valkey. No envíes la respuesta original al journal.

## Activación por origen

1. Ejecuta el lector en la misma red privada que el servicio. Configura primero una sola integración, cada 60 s con tiempo de espera del productor de 5 s. Antes de programarlo, prueba el comando sin `--directorio` y revisa que los valores coinciden con la aplicación. La plantilla presupone un productor por alias y destino. No juntes instancias de PostgreSQL en un único fichero.
2. Para entradas Prometheus instala `prometheus-client==0.26.0` en un entorno Python aislado del lector. Para las demás entradas basta Python 3.10 o posterior. Usa un directorio dedicado con bit setgid para heredar el grupo de lectura del colector [textfile](https://github.com/prometheus/node_exporter#textfile-collector) de Node Exporter. Define `TEXTFILE_DIR` en el entorno privado. Los archivos finales son 0640. No concedas al exportador acceso de escritura. Si el LXC carece de Node Exporter, hace falta incorporar una vía privada de recogida antes de desplegar sus paneles. No publiques los endpoints para salvar esa distancia.
3. Tras tres ciclos comprueba el número de series y `node_textfile_scrape_error`, si está disponible. Contrasta los recuentos en la aplicación. Instala la vista en la carpeta de provisioning solo si tienes las fuentes necesarias. Para una activación parcial conserva únicamente los paneles ya alimentados en la copia de destino. El panel de continuidad exige `job="node"`, el estado `up` del destino y la misma fuente Prometheus que el resto. No requiere variables.
4. Al actualizar, revalida el contrato y usa un solo escritor por alias. Para revertir retira la vista opcional, para únicamente los temporizadores nuevos y retira sus archivos `app-*.prom` identificados durante la implantación. Conserva los demás ficheros, el histórico y las credenciales anteriores.

El resumen cuenta **fuentes recientes**, incluidas las lecturas fallidas, con antigüedad de 0 a 180 s. Los gráficos funcionales exigen además `homelab_app_read_success == 1`. Una fuente ausente, un reloj adelantado o un Node Exporter inaccesible dejan huecos. Una respuesta correctamente interpretada no demuestra que la aplicación esté sana. Si un tipo de respuesta HTTP no ha aparecido, no se inventa una serie de cero. Las tasas se calculan antes de cualquier comparación entre servicios y requieren al menos dos lecturas. El adaptador publica totales por servicio. Si cambian las series constituyentes, por ejemplo tras una recarga de Caddy, un descenso del total puede parecer un reinicio. Revisa cambios de etiquetas y reinicios de procesos antes de atribuir un pico.

## Bases de datos

Ejemplos desde `stacks/observabilidad` en el entorno privado de **cada motor**. Usa únicamente el comando correspondiente y las credenciales privadas de sus clientes. Para PostgreSQL configura el servicio `lectura` en el fichero de servicio del cliente. Para MongoDB y Redis/Valkey se asume un cliente local ya autorizado. Si requieren autenticación, aporta las credenciales mediante el mecanismo protegido del cliente antes de probarlo. Evita contraseñas en argumentos.

```bash
set -o pipefail
PGSERVICE=lectura psql -v ON_ERROR_STOP=1 -XqAt -f propuestas/base.sql |
  python3 propuestas/servicios.py postgresql --directorio "${TEXTFILE_DIR:?}"
mongosh --quiet --eval "$(cat propuestas/base.js)" |
  python3 propuestas/servicios.py mongodb --directorio "${TEXTFILE_DIR:?}"
redis-cli --raw INFO clients memory stats |
  python3 propuestas/servicios.py redis --directorio "${TEXTFILE_DIR:?}"
valkey-cli --raw INFO clients memory stats |
  python3 propuestas/servicios.py valkey --directorio "${TEXTFILE_DIR:?}"
```

- [PostgreSQL](../propuestas/base.sql) usa una transacción de lectura acotada a 3 s y [estadísticas de la base actual](https://www.postgresql.org/docs/16/monitoring-stats.html). Se verificó con un rol sin `pg_monitor` en una base de laboratorio con CONNECT. Incluye tamaño, sesiones, confirmaciones, reversiones y deadlocks. El propio sondeo añade actividad. Para Immich comprueba también la versión de su imagen específica antes de habilitarlo.
- [MongoDB](../propuestas/base.js) usa [serverStatus](https://www.mongodb.com/docs/manual/reference/command/serverstatus/) y `hello` para conexiones, capacidad disponible, operaciones y aceptación de escrituras. Requiere autorización para `serverStatus`. El piloto fue un motor aislado sin réplica. `isWritablePrimary` no permite confirmar la sincronización de réplicas.
- [Redis y Valkey](https://redis.io/docs/latest/commands/info/) requieren solo `INFO` y acceso de conexión. No enumeran claves. La cuota de clientes incluye al lector. Cada API informa de sus propios contadores, por lo que un incremento no representa necesariamente actividad de un usuario.

## Acceso, red y aplicaciones

En el **LXC correspondiente**, prueba cada orden por separado. El acceso a Caddy debe ser exclusivamente local y limitado al GET de métricas. Si el usuario de monitorización tendría acceso a toda la API administrativa, usa un lector local restringido o un proxy de solo lectura. El formato de Tailscale requiere los permisos locales de `tailscale metrics print`.

```bash
set -o pipefail
curl -q --max-time 5 -fsS http://127.0.0.1:2019/metrics |
  python3 propuestas/servicios.py caddy --directorio "${TEXTFILE_DIR:?}"
tailscale metrics print |
  python3 propuestas/servicios.py tailscale --directorio "${TEXTFILE_DIR:?}"
```

Para el resto, desde **la red de cada servicio**, define la ruta absoluta de un fichero privado de curl, modo 0600, con URL, método GET y cabeceras estrictamente necesarias. Evita redirecciones, parámetros con tokens y opciones de volcado. Sustituye el alias de ejemplo por el de la tabla.

```bash
set -o pipefail
curl -q --config "${CURL_CONFIG:?}" --max-time 5 --fail --silent |
  python3 propuestas/servicios.py immich --directorio "${TEXTFILE_DIR:?}"
```

| Alias | Entrada comprobada o contrato a contrastar | Alcance |
| --- | --- | --- |
| `caddy` | `/metrics` en Caddy 2.11.9, métrica de recarga y número de destinos declarados sanos. En laboratorio con `metrics` activado se verificaron HTTP 204 y 502. | El panel HTTP usa la clase de código de `caddy_http_request_duration_seconds_count`. No cuenta tráfico de administración. Confirma con una ruta conocida que la versión y los handlers no multiplican las peticiones. |
| `authentik`, `authentik-eventos` | `/metrics` de un servidor interno 9300 para la suma de tareas y [volumen de eventos](https://github.com/goauthentik/authentik/blob/version/2026.8.7/authentik/events/api/events.py) en `/api/v3/events/events/volume/?history_days=1` para accesos. | Solo agrega `login` y `login_failed`. Usa un lector limitado a la vista agregada. Si no puede autorizarse con ese alcance, omite la integración. Un resultado sin eventos visibles queda sin datos. |
| `tailscale`, `pihole` | Contadores de bytes enviados y recibidos y descartes de salida del cliente local. [Resumen DNS de FTL 6.9](https://github.com/pi-hole/FTL/blob/v6.9/src/api/docs/content/specs/stats.yaml) en `/api/stats/summary`. | No se incluyen pares, rutas ni consultas individuales. Para confirmar la resolución o el acceso por VPN de un dispositivo hace falta una prueba desde ese cliente. |
| `jellyfin`, `navidrome` | [Sesiones de Jellyfin](https://github.com/jellyfin/jellyfin/blob/v12.4/Jellyfin.Api/Controllers/SessionController.cs) con `GET /Sessions`. [Navidrome](https://github.com/navidrome/navidrome/blob/v0.64.2/core/metrics/prometheus.go) expone `/metrics` en la red interna. | Reproducciones sin pausa y subconjunto transcodificado cuando se conoce el método. Procesa la respuesta de Jellyfin solo en origen. Para Navidrome se permiten álbumes y medios, además del instante de escaneo cuando existe. |
| `immich` | [Colas](https://github.com/immich-app/immich/blob/v4.0.1/server/src/controllers/queue.controller.ts) en `/api/queues`. | Suma de trabajos activos, fallidos, en espera y retrasados. Endpoint administrativo con permiso de lectura de colas. No usar la ruta de trabajos individuales ni una clave completa. |
| `radarr`, `sonarr`, `seerr`, `qbittorrent` | `/api/v3/queue/status` en los dos primeros, [resumen de solicitudes](https://github.com/seerr-team/seerr/blob/v3.5.2/server/routes/request.ts) en `/api/v1/request/count` y `/api/v2/transfer/info` en el cliente de descargas. | Solo recuentos, indicadores de error y aviso, y velocidades globales. La cola de cada gestor puede contener elementos coincidentes. |

Overleaf queda cubierto por su sonda y los motores que usa. No se infieren compilaciones correctas ni fallidas de HTTP, MongoDB o Redis. Se necesitarían eventos normalizados del compilador. Para los demás servicios sin señal funcional comprobable se mantienen las [sondas candidatas](integraciones.md) hasta poder verificar otros orígenes.

## Repetir pruebas en un equipo local

Desde `stacks/observabilidad`, con Docker local y sin acceder a la red del homelab. El laboratorio crea un solo motor cada vez, sin red, sin datos ni volúmenes externos. Se eliminan los contenedores y sus volúmenes anónimos al terminar. Las imágenes pueden permanecer en la caché.

```bash
(
  set -eu
  entorno=$(mktemp -d)
  trap 'rm -r -- "$entorno"' EXIT
  python3 -m venv "$entorno"
  export PATH="$entorno/bin:$PATH"
  python3 -m pip install --no-cache-dir prometheus-client==0.26.0
  python3 -B propuestas/test_servicios.py
  tests/servicios.sh
)
```

Las diez pruebas del adaptador incluyen entradas inválidas y la sustitución de una lectura previa ante un fallo. Se verificaron PostgreSQL 16, MongoDB 8, Redis 7.4, Valkey 9, Caddy 2.11.9 y Navidrome 0.64.2 con sus binarios reales en Docker. Los ensayos produjeron respectivamente 7, 8, 7, 7, 5 y 4 series, validadas con promtool. Las otras transformaciones se comprobaron con entradas sintéticas. Estos seis orígenes, si aportaran 38 series a Node Exporter con scrape cada 15 s, añadirían 218 880 muestras diarias aunque se actualicen cada minuto. A 2 B por muestra son unos 38 MiB en 90 días solo de datos comprimidos, sin índices, WAL ni espacio para compactar. El número real depende de los códigos HTTP y familias emitidos. Mide los recursos y la cardinalidad antes de continuar con cada servicio.
