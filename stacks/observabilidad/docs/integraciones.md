# Integraciones por servicio

Las plantillas de este documento requieren activación explícita. El [estado de entrega](entrega.md) indica cuáles se han llegado a desplegar. **B** exige activar una fuente existente, **C** incorporar un exportador, **D** procesar una API, una tarea o registros y **E** indica una conclusión sin respaldo suficiente. Los endpoints descritos son candidatos hasta verificar la versión, las etiquetas y la cobertura en cada instalación. Los ocho dashboards base no dependen de estos adaptadores.

## Secuencia de trabajo

1. Comprueba primero el estado externo en [Kuma](../README.md#disponibilidad-con-kuma). Una conexión TCP solo confirma que el puerto acepta conexiones.
2. En cada origen habilita **una** fuente. Limita la red a Prometheus y exige TLS verificado fuera de una red aislada. Conserva una copia privada de los ficheros originales y los permisos. Solo los alias técnicos de un catálogo fijo deben aparecer como dimensiones. No uses identificadores, URLs ni mensajes como etiquetas.
3. En el LXC de observabilidad incorpora **solo el elemento de la lista** `scrape_configs` de la propuesta correspondiente dentro de `configs.prometheus.content` en la copia privada del Compose. Sustituye el destino de ejemplo. Conserva los demás trabajos y toda la sección de almacenamiento. Un fragmento independiente no sirve para reemplazar el fichero completo.
4. Valida antes de aplicar. Tras aprobar el cambio, recrea únicamente Prometheus con el Compose verificado, espera tres intervalos y comprueba la fuente. Compara los agregados con la aplicación. Solo entonces incorpora su dashboard. En cada actualización repite la verificación de etiquetas y resultados.
5. Para revertir, retira primero el dashboard opcional y el trabajo incorporado. Reaplica el Compose previo de Prometheus. Restaura la configuración del servicio afectado y retira únicamente las cuentas y procesos añadidos en esa fase. Conserva los volúmenes y los históricos.

En el clon de revisión, desde `stacks/observabilidad`, valida las plantillas sin contactar con las aplicaciones. Usa la imagen fijada en el proyecto.

```bash
image=$(awk '/image: prom\/prometheus/ {print $2}' compose.yaml)
for job in rdpanel mssql; do
  docker run --rm --network none --entrypoint=/bin/promtool \
    -v "$PWD/propuestas:/tests:ro" "$image" check config "/tests/$job.yaml"
done
```

En el LXC de observabilidad, desde el mismo directorio, comprueba primero la sintaxis **antes de desplegar**. El filtro extrae únicamente la configuración de Prometheus. `--syntax-only` no verifica los archivos externos. Para comprobarlos ejecuta también la validación completa con los mismos montajes en el entorno de ensayo. No vuelques la resolución completa de Compose en un registro.

```bash
(
  set -euo pipefail
  docker compose config --quiet
  image=$(awk '/image: prom\/prometheus/ {print $2}' compose.yaml)
  docker compose config --format json |
    python3 -c 'import json,sys; print(json.load(sys.stdin)["configs"]["prometheus"]["content"])' |
    docker run --rm --network none -i --entrypoint=/bin/promtool "$image" check config --syntax-only /dev/stdin
)
```

Solo en la fase autorizada, en el mismo LXC, el siguiente paso interrumpe brevemente la recogida. No repitas el comando si la configuración no ha cambiado.

```bash
docker compose up -d --wait --wait-timeout 90 --no-deps --force-recreate --pull never prometheus
```

Después de la espera, comprueba los resultados sin imprimir direcciones. En cada trabajo debe haber un único destino, `up=1` y las familias previstas. Si faltan, investiga el origen antes de interpretar el panel.

```bash
for job in rustdesk-panel mssql; do
  curl -fsSG http://127.0.0.1:9090/api/v1/query --data-urlencode "query=min by(job) (up{job=\"$job\"})"
  curl -fsSG http://127.0.0.1:9090/api/v1/query --data-urlencode "query=count by(__name__) ({job=\"$job\"})"
done
```

## B · RustDesk y RD Panel

[RD Panel 0.30.0](https://github.com/bropines/rdpanel/blob/v0.30.0/docs/monitoring.md) ofrece Prometheus en el mismo listener del panel. Se comprobaron en loopback las nueve familias agregadas de [rdpanel.yaml](../propuestas/rdpanel.yaml). Prometheus ya las recoge a través del [lector local de Proxmox](../colectores/README.md#rd-panel-mediante-el-agente-de-proxmox) y Node Exporter. La vista usa el JSON generado y controla la antigüedad de cada lectura.

### Alternativa de acceso directo para otras instalaciones

No aplicar a la instalación actual. Esta alternativa exige acceso directo al puerto del panel y usa el JSON estático. No combinar las dos rutas.

En el host Docker de RD Panel, desde `stacks/rustdesk/rdpanel`, añade este fichero privado y revisa cómo se resuelve junto al Compose base. En el `.env` privado define `MONITOR_CIDR` con **una sola IP de origen** de Prometheus y máscara de host. Ten en cuenta la traducción de direcciones. Mantén bloqueado `/metrics` en el proxy externo y desactiva el desglose por equipo también en los ajustes del panel.

```bash
(
  set -eu
  set -C
  umask 077
  cat > metricas.private.yaml <<'YAML'
services:
  panel:
    environment:
      RDPANEL_METRICS_ALLOW: "127.0.0.0/8,::1/128,${MONITOR_CIDR:?Falta el origen de Prometheus}"
      RDPANEL_METRICS_PER_DEVICE: "false"
YAML
  docker compose -f compose.yaml -f metricas.private.yaml config --quiet
)
```

La siguiente orden puede cortar conexiones activas. En una ventana autorizada, tras revisar la configuración anterior, ejecuta en el mismo host y conserva los dos `-f` en futuras actualizaciones.

```bash
docker compose -f compose.yaml -f metricas.private.yaml up -d --wait --no-deps panel
```

Comprueba desde la red de monitorización que el acceso directo al puerto privado 21114 funciona y desde otras redes que sigue denegado. No autorices un proxy compartido para solucionar un 403. Para revertir, usa el mismo comando con el conjunto de ficheros previo.

| Señal | Interpretación y límites |
| --- | --- |
| `/healthz` en Kuma | Verifica HTTP y el cuerpo con `db` y `status` correctos para confirmar el acceso a la base de datos. |
| `rdpanel_hbbs_up` y `rdpanel_presence_*` | Presencia según el último sondeo. Calcula desconectados solo si el sondeo es válido y conocidos ≥ en línea. El total representa equipos seguidos por el servicio. Para conocer las identidades, accede al panel privado. |
| `rdpanel_hbbr_usage_up` y `rdpanel_hbbr_relay_*` | El primero valida la consulta de uso. Las sesiones son solo relay. Los bytes se refieren a conexiones aún abiertas y pueden bajar al cerrarse. La tasa en bit/s puede quedar congelada durante la inactividad. Comprueba también TCP 21117 en Kuma. |
| `rdpanel_hbbs_poll_errors_total` y `rdpanel_hbbr_usage_errors_total` | Contadores de errores de sondeo. Para estudiar una subida, usa al menos cuatro intervalos de 30 s. No equivalen a fallos de conexión de cada usuario. |

**D/E**. El historial de conexiones requiere validar la auditoría de clientes y su cobertura. No se puede reconstruir el total exacto de bytes transferidos a partir del indicador de conexiones abiertas ni inferir sesiones directas de las del relay. Se excluyen métricas por dispositivo y rutas de administración.

## C · SQL Server 2025

La sonda TCP de 1433 comprueba la conexión. La vista [10 · Bases de datos](../opcionales/sql.json) añade actividad global de SQL Server y E/S de la base de uso propio. Mantiene el UID `homelab-sql`. Las bases internas de aplicaciones quedan fuera de esta vista.

**En producción.** La [vista generada para el canal privado](../colectores/sql.md) recoge los agregados mediante el cliente local de SQL Server. Comparte el socket de Docker y la recogida de 60 s. No requiere instalar el trabajo `mssql`, modificar la configuración de Prometheus ni ejecutar SQL Exporter. La receta de red al final de esta sección es una alternativa de laboratorio con el mismo UID.

**Ensayo previo.** Se validaron los 14 agregados en SQL Server Developer 2025 y se repitió el [ensayo transaccional](../propuestas/ensayo_mssql.py) en la base real. La sesión de prueba usó un login deshabilitado mediante `EXECUTE AS LOGIN`, dos módulos firmados y un permiso del certificado en `master`. Se cotejaron actividad, espacio y contadores con lecturas administrativas anterior y posterior. Se comprobó el rango de uso del registro y TempDB. La transacción se revirtió y una segunda conexión confirmó la retirada de todos los objetos del ensayo. Tras autorizar el alta permanente se crearon los objetos definitivos, se validaron tres ciclos y se publicó la vista.

**Prueba aislada.** El [laboratorio](../tests/sqlserver.py) utiliza la imagen fijada en el Compose de SQL Server, credenciales efímeras y una instancia sin red exterior. Comprueba el rechazo sin firma, la lectura restringida, dos peticiones largas, un bloqueo y su recuperación. El exportador se conecta solo por loopback. La excepción de validación del certificado del laboratorio no debe trasladarse al DSN de red. Para repetir, revisa y acepta la licencia Developer, ten la imagen en Docker local y proporciona el binario ejecutable de [SQL Exporter 0.25.0](https://github.com/burningalchemist/sql_exporter/releases/tag/0.25.0) tras cotejar su archivo comprimido con la suma publicada. Ejecuta desde `stacks/observabilidad`.

```bash
python3 -B propuestas/test_mssql.py
sql_exporter -config.check -config.file=propuestas/sql-exporter.yaml
python3 -B tests/sqlserver.py "$(command -v sql_exporter)"
OPCIONALES=1 ESCENARIO=caida bash tests/laboratorio.sh python3 -B tests/sql_estados.py
```

**Diagnóstico en Grafana.** En el lector activo también se considera fallida una lectura caducada. En laboratorio el exportador siguió respondiendo HTTP 200 al retirar una firma o el permiso del certificado. El [trabajo de Prometheus](../propuestas/mssql.yaml) conserva únicamente los 14 indicadores previstos. La vista cuenta los valores válidos por destino. Las tasas de E/S requieren que los contadores sigan presentes en el instante consultado.

| Recogida | Interpretación |
| --- | --- |
| Completa | Llegan los 14 indicadores. Cero peticiones es un valor válido. |
| Parcial | Llegan de 1 a 13. Al perder la firma de actividad se conservaron los nueve indicadores de recursos. |
| Sin métricas | La respuesta fue válida pero faltan todos los indicadores SQL. Revisa consultas y permisos. |
| Fallida | Prometheus no pudo completar la recogida. Contrasta la sonda de 09 y el estado del contenedor en 04. |
| Sin fuente | Falta la serie de recogida. Revisa el destino y el periodo seleccionado. |

**Alternativa de laboratorio con SQL Exporter.** La [plantilla](../propuestas/sql-exporter.yaml) limita a una conexión y 5 s las dos consultas de cada minuto. Para centralizar el exportador hay que validar el nombre y la cadena TLS del motor desde el LXC de observabilidad. Mientras falte esa validación, mantener el piloto aislado. No exponer el puerto del exportador. El presupuesto de 14 indicadores y cinco series automáticas a 60 s equivale a unos 2,35–4,70 MiB de muestras en 90 días a 1–2 bytes por muestra, antes de índices. Revisar la compactación y la retención antes de activar la fuente. Estos son los pasos para una instalación autorizada.

1. En SQL Server, prepara **en la base que se quiere medir** los procedimientos `dbo.ResumenObservabilidad` y `dbo.RecursosObservabilidad` con los cuerpos de [actividad](../propuestas/mssql.sql) y [recursos](../propuestas/mssql-recursos.sql). Configura esa misma base en el DSN privado, sustituyendo el ejemplo `monitor`. Los archivos solo contienen consultas. El administrador debe [firmar ambos módulos](https://learn.microsoft.com/en-us/sql/relational-databases/tutorial-signing-stored-procedures-with-a-certificate) y asociar la parte pública del certificado en `master` a un login de certificado con `VIEW SERVER PERFORMANCE STATE`. Restringe al usuario del exportador a conexión y ejecución de estos dos procedimientos. Comprueba el acceso del módulo firmado a TempDB sin conceder al lector visibilidad general de las DMV. Repite la firma después de cada cambio.
2. Verifica desde una segunda sesión controlada que la primera aparece en los totales y que el usuario de monitorización no puede leer texto de otras sesiones. La consulta debe fallar si pierde la visibilidad necesaria. Excluye la propia sesión, cuenta [sesiones de usuario](https://learn.microsoft.com/en-us/sql/relational-databases/system-dynamic-management-views/sys-dm-exec-sessions-transact-sql), [solicitudes en curso](https://learn.microsoft.com/en-us/sql/relational-databases/system-dynamic-management-views/sys-dm-exec-requests-transact-sql), solicitudes con bloqueador positivo, las que llevan ≥5 s y [segundos desde el arranque](https://learn.microsoft.com/en-us/sql/relational-databases/system-dynamic-management-views/sys-dm-os-sys-info-transact-sql). Puede omitir episodios breves entre muestras. La duración incluye esperas.
3. En el LXC de observabilidad, con el binario verificado y desde `stacks/observabilidad`, prepara la copia privada. Configura el DSN mediante el gestor de secretos o editando el fichero local con modo 0600 para el usuario dedicado. Respeta el nombre TLS, la CA y la codificación de URL. No uses `sa` ni credenciales en argumentos.

```bash
install -d -m 700 secrets
test -e secrets/sql-exporter.yaml || install -m 600 propuestas/sql-exporter.yaml secrets/sql-exporter.yaml
sql_exporter -config.check -config.file=secrets/sql-exporter.yaml
```

4. Arranca en primer plano solo para comprobar desde el propio LXC. Para la recogida periódica usa una red privada compartida con Prometheus, sin puertos publicados. Gestiona el proceso con un servicio sin privilegios. Integra [mssql.yaml](../propuestas/mssql.yaml) según la secuencia inicial. Para deshacer, para el proceso y retira la autorización específica.

```bash
sql_exporter -config.file=secrets/sql-exporter.yaml -web.listen-address=127.0.0.1:9399
```

En otra consola del mismo LXC, durante la prueba en loopback, deben aparecer 14 líneas sin etiquetas de cliente. Comprueba las unidades y cada familia antes de activar la vista. Al actualizar, revalida el contrato y contrasta de nuevo tras tres ciclos. Para revertir, sigue la secuencia inicial y revoca únicamente los permisos concedidos en este piloto.

```bash
curl -fsS http://127.0.0.1:9399/metrics | grep '^homelab_mssql_'
```

| Alcance | Interpretación del procedimiento de recursos |
| --- | --- |
| Instancia | Conexiones de usuario sin las conexiones secundarias de MARS y sin el lector. Las [extensiones asignadas de TempDB](https://learn.microsoft.com/en-us/sql/relational-databases/system-dynamic-management-objects/sys-dm-db-file-space-usage-transact-sql?view=sql-server-ver17) incluyen páginas que aún pueden estar vacías. |
| Base configurada | Ficheros de datos asignados en páginas de 8192 B y [registro de transacciones](https://learn.microsoft.com/en-us/sql/relational-databases/system-dynamic-management-objects/sys-dm-db-log-space-usage-transact-sql?view=sql-server-ver17) en bytes. Un crecimiento del fichero puede dejar espacio interior libre. |
| E/S de la base | [Contadores y tiempos de espera](https://learn.microsoft.com/en-us/sql/relational-databases/system-dynamic-management-objects/sys-dm-io-virtual-file-stats-transact-sql?view=sql-server-ver17) sumados sobre sus ficheros. La espera media usa el cociente de las tasas de 5 min, con divisor positivo y conversión a milisegundos. Una reconexión de la base o un cambio de ficheros puede discontinuar la serie. |

No sumes valores de instancia si en el futuro se consulta más de una base. Los lotes por segundo y los interbloqueos requieren contrastar por separado los tipos y dimensiones de los [contadores del motor](https://learn.microsoft.com/en-us/sql/relational-databases/system-dynamic-management-views/sys-dm-os-performance-counters-transact-sql). Las peticiones bloqueadas no equivalen a interbloqueos y una sesión no implica que haya una petición en curso. El consumo del LXC incluye otros procesos.

## B–D · Aplicaciones, red y datos

Consulta la [guía del lector y la vista de aplicaciones](aplicaciones.md) para probar los adaptadores, sus permisos y la retirada por origen. La tabla siguiente incluye también alternativas que requieren más permisos o procesos.

Antes de habilitar una ruta de métricas en el mismo puerto de una aplicación, exclúyela del proxy de usuarios. Prueba en la red privada de cada stack y revisa qué identifica cada serie. Si una familia contiene datos personales, descártala completa o agrega en origen. Eliminar una etiqueta de varias series distintas puede producir duplicados con la misma marca temporal.

| Ubicación y fuente opcional | Qué validar antes de incorporar | Permisos, alternativa y límites |
| --- | --- | --- |
| LXC de identidad · B/D [Authentik](https://docs.goauthentik.io/sys-mgmt/ops/monitoring) | Compara `/-/health/live/` con `/-/health/ready/` del servidor para aislar fallos de PostgreSQL. Revisa por separado servidor y worker en su puerto interno 9300. | No requiere autenticación en ese puerto. Mantén su aislamiento. Para éxitos y fallos de acceso, valida primero las etiquetas agregadas disponibles o transforma eventos en origen. La respuesta del documento de descubrimiento OIDC comprueba disponibilidad, no el inicio de sesión completo. |
| LXC del proxy · B [Caddy](https://caddyserver.com/docs/metrics) | Activa la opción global `metrics` en la copia de prueba. Examina códigos por clase y distribución de duración. Cuenta una sola vez cada petición verificando ruta y versión. | Conserva la API administrativa en loopback. Usa un lector local o un listener dedicado y restringido. Evita `per_host` y rutas dinámicas. Verifica caducidad TLS desde el cliente, por ejemplo con Kuma. |
| LXC de red · B/D [Tailscale](https://tailscale.com/docs/reference/tailscale-client-metrics) y [Pi-hole](https://docs.pi-hole.net/api/auth/) | Desde Tailscale ≥1.78 comprueba localmente `tailscale metrics print` y conserva solo contadores agregados. En Pi-hole contrasta la API de la versión local con el resumen de consultas, bloqueos y caché. | Usa sesión específica de corta duración si es necesaria y nunca la pongas en la URL. Descarta nombres de dominio, IP, pares y rutas. Alternativa sin credenciales para DNS y VPN, sondas externas de resolución y conectividad. |
| Stack de Authentik o Immich · C [PostgreSQL](https://github.com/prometheus-community/postgres_exporter/blob/master/docs/database-permissions.md) | Conexiones frente al límite, transacciones abortadas, bloqueos y actividad de escritura. | Un usuario de monitorización por instancia con conexión y vistas necesarias. Evalúa `pg_monitor` y sus permisos antes de otorgarlo. Excluye texto de consultas y desglose por usuario. Alternativa básica con `pg_isready`. |
| VM · C [MongoDB de Overleaf](https://github.com/percona/mongodb_exporter) | Estado del primario, conexiones, fallos de réplica y caché. | Mantén el exportador en la red del stack. Con autenticación, revisa `clusterMonitor` en admin y `read` en local para los colectores requeridos. Si la instancia carece de autenticación, un cliente con acceso directo puede tener permisos excesivos. Prefiere entonces el estado del healthcheck. No ejecutes el healthcheck de inicialización manualmente como sonda. |
| VM · C [Redis de Overleaf y Valkey de Immich](https://github.com/oliver006/redis_exporter) | Memoria, expulsiones, clientes y persistencia. Comprueba los dos motores por separado. | Cuenta ACL limitada a comandos de lectura necesarios, sin exploración de claves, clientes individuales ni comandos administrativos. Prueba primero `PING` e `INFO` locales. Confirma la compatibilidad con Valkey antes de instalar. |
| VM · B/D [Immich](https://docs.immich.app/install/environment-variables/) | Ensaya `IMMICH_TELEMETRY_INCLUDE=api,job` en el servicio `immich-server`. Confirma en red interna los puertos 8081 y 8082 de API y trabajos. | Excluye rutas, álbumes, IDs y ficheros. Para trabajos pendientes o fallidos exige conteos por cola verificables. El estado HTTP del servidor no implica que el aprendizaje automático esté operativo. |
| VM · B/D [Jellyfin](https://jellyfin.org/docs/general/networking/monitoring/) | Primero `/health`. En ensayo habilita `EnableMetrics` y revisa `/metrics`. Contrasta con una reproducción y una transcodificación de prueba. | Si faltan conteos simultáneos, considera una API agregada local con credencial de lectura. Sin ese permiso o sin filtrado en origen, conserva solo la sonda. No registres títulos, usuarios ni dispositivos. |
| VM · B/D [Música](../../music/compose.yaml) | Requiem `/health`, Aurral `/api/health/live`, Navidrome `/ping` desde sus redes respectivas. [Navidrome](https://www.navidrome.org/docs/usage/configuration-options/) permite ensayar `ND_PROMETHEUS_ENABLED=true`. | Mantén las redes internas. No reutilices claves administrativas. Para tamaños de biblioteca, fallos de indexación y tiempos de respuesta exige contadores agregados documentados. |
| VM · D [Radarr](https://radarr.video/docs/api/), [Sonarr](https://github.com/Sonarr/Sonarr/blob/develop/src/Sonarr.Api.V3/openapi.json) y [Seerr](https://github.com/seerr-team/seerr/blob/develop/server/routes/request.ts) | Valida `GET /api/v3/queue/status` en los dos primeros y el resumen de solicitudes pendientes en la versión local de Seerr. | Pon el lector junto al servicio. Si la API solo concede acceso total, limita los métodos y rutas mediante un intermediario privado o usa las sondas existentes. Evita títulos, búsquedas y solicitantes. |
| VM · D [qBittorrent](https://github.com/qbittorrent/qBittorrent/wiki/WebUI-API-%28qBittorrent-5.0%29) | `GET /api/v2/transfer/info` permite validar velocidades globales en B/s y conectividad. Comprueba si comparte espacio de red con la VPN antes de atribuir tráfico. | Solo desde el entorno local y con sesión privada. No exportes cookies, pares, nombres, hashes ni listas de descargas. |
| VM · B/D [Media](../../media/compose.yaml), Overleaf y Vaultwarden | Prowlarr `/ping`, Bazarr `/`, FlareSolverr `/health` si está habilitado, Overleaf `/status`, Vaultwarden `/alive`. Distingue HTTP de una operación funcional. | Conserva las sondas existentes. Para compilaciones fallidas, errores de indexación y de acceso exige eventos de resultado normalizados en el origen. Nunca exportes documentos, bóvedas, direcciones ni contenido de peticiones. |

En cada piloto mide primero la disponibilidad externa y añade después una familia funcional. Rechaza una incorporación que exija credenciales administrativas compartidas. Como diagnóstico local en **la VM**, desde el directorio de cada stack, puedes inspeccionar el estado que ya recoge Docker, sin consultar sus variables ni los registros de salud.

```bash
docker compose ps -aq | xargs -r docker inspect --format \
  '{{index .Config.Labels "com.docker.compose.service"}} {{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}sin-sonda{{end}}'
```

## D · Copias y restauración

Referencia anterior, fuera del alcance de la ampliación actual.

La auditoría encontró una tarea de Proxmox deshabilitada. No hay evidencia suficiente para dar por cubiertos los servicios. El colector de información de copias de PVE Exporter está desactivado en el Compose. La existencia de un archivo o el resultado agregado de una tarea con varios invitados no demuestra la integridad de cada copia.

[El adaptador de informes](../propuestas/copias.py) convierte un informe por servicio a [textfile de Node Exporter](https://github.com/prometheus/node_exporter#textfile-collector) sin leer respaldos ni acceder a sus credenciales. Necesita un productor de informes de confianza. En el host con el planificador, correlaciona el estado final por invitado de [vzdump](https://pve.proxmox.com/pve-docs/vzdump.1.html) o la herramienta nativa de cada base con una comprobación de integridad independiente y con el [ensayo de restauración](../../../docs/copias.md). Conserva el inventario de cobertura en privado.

| Campo entero | Contrato del productor |
| --- | --- |
| `captura`, `activa` | Instante Unix en segundos de la última **lectura correcta** del planificador y tarea habilitada (1) o deshabilitada (0). Obligatorios. |
| `fin`, `salida`, `integridad` | Para el último intento terminado, fecha Unix y código de salida. Integridad opcional, 1 si se verificó y 0 si falló. Solo se reconoce éxito con salida 0 **e** integridad 1. Con salida 0 sin verificación se omite el indicador. |
| `duracion`, `bytes`, `retencion_dias` | Duración en segundos y tamaño del intento, si constan. La retención describe la política temporal y se exporta en segundos. Omite este campo en políticas por número de copias. |
| `exito_anterior`, `restauracion_probada` | Instantes Unix opcionales de la última copia anterior con integridad verificada y de la última restauración satisfactoria con prueba de aplicación. No los deduzcas de la fecha de modificación. |

Prueba local desde `stacks/observabilidad` con datos sintéticos. No copies el resultado de este ejemplo a un exportador real.

```bash
python3 -B propuestas/test_copias.py
echo '{"captura":100,"activa":1,"fin":80,"salida":1,"exito_anterior":30}' |
  python3 propuestas/copias.py pve
```

Solo cuando exista el productor, en el host correspondiente y desde el mismo directorio, define `TEXTFILE_DIR` con el directorio configurado en Node Exporter y `INFORME` con la ruta privada a un informe real ya validado. La cuenta del adaptador necesita lectura del informe y escritura en el directorio controlado. Concede lectura del fichero final al grupo del exportador. El siguiente ejemplo exige que ese grupo ya se herede en el directorio. Usa un único proceso escritor por servicio.

```bash
(
  set -eu
  umask 027
  tmp=$(mktemp "${TEXTFILE_DIR:?}/.pve.XXXXXX")
  trap 'rm -f "$tmp"' EXIT
  python3 propuestas/copias.py pve < "${INFORME:?}" > "$tmp"
  chmod 640 "$tmp"
  mv "$tmp" "$TEXTFILE_DIR/backup-pve.prom"
)
```

Antes de habilitar [el dashboard opcional](../opcionales/copias.json) comprueba un ciclo completo. Exige una lectura reciente de `homelab_backup_report_timestamp_seconds`, compara la edad de `homelab_backup_success_timestamp_seconds` con el objetivo por servicio y separa el último intento de `homelab_backup_restore_test_timestamp_seconds`. Si el lector deja de actualizar el fichero, la muestra de Prometheus aún parecerá fresca. Alerta por la fecha del informe o su ausencia. Nunca contabilices como cubiertos los servicios que faltan del catálogo esperado. Para revertir, desactiva únicamente el productor añadido y retira su fichero `.prom`.

## D · Piloto de Loki y Alloy

La [evaluación de un Alloy central](centralizacion.md) amplía este primer ensayo con dos orígenes, certificados de cliente, pruebas de ráfagas y límites de memoria. Las instrucciones siguientes corresponden al ensayo inicial local.

Primero usa eventos normalizados. Un emisor local solo debe emitir dos palabras por línea, por ejemplo `error http_5xx`, sin texto libre, IP, URL, cabeceras, parámetros ni identificadores. No se incluyen adaptadores para registros crudos. [Alloy](../propuestas/eventos.alloy) lee **un fichero concreto**, descarta formatos desconocidos y transmite únicamente el código del evento y etiquetas acotadas. Excluye `filename` y limita a dos líneas/s con ráfagas de diez. Este límite descarta eventos bajo carga. No sirve de libro de auditoría ni para calcular tasas exactas.

[La configuración local de Loki](../propuestas/loki.yaml) enlaza HTTP y gRPC a loopback, emplea almacenamiento propio y [retención](https://grafana.com/docs/loki/latest/operations/storage/retention/) de 72 h con TSDB, índice diario y un compactor. La eliminación es asíncrona. No expongas el proceso directamente a la red. Para una implantación distribuida, usa una instancia separada con disco acotado y un proxy autenticado con TLS, rutas distintas de escritura para agentes y lectura para Grafana. El piloto no incluye ese proxy. No montes el socket de Docker ni el sistema de archivos raíz en Alloy.

Desde `stacks/observabilidad` en el equipo de pruebas con Docker local y binarios Linux verificados de [Loki 3.7.11](https://github.com/grafana/loki/releases/tag/v3.7.11) y [Alloy 1.23.0](https://github.com/grafana/alloy/releases/tag/v1.23.0) en PATH, ejecuta el laboratorio [sin red](../tests/logs.sh).

```bash
loki -config.file=propuestas/loki.yaml -verify-config=true
alloy validate propuestas/eventos.alloy
LOKI="$(command -v loki)" ALLOY="$(command -v alloy)" tests/logs.sh
python3 -B propuestas/enlace_logs.py caddy
```

Si el archivo de la distribución no conserva el permiso de ejecución, aplica `chmod u+x` únicamente a los binarios de prueba tras verificar su SHA-256. El ensayo limita el almacenamiento de trabajo a 256 MiB en memoria y el contenedor a 768 MiB. Primero comprueba el rechazo de tres entradas inválidas y la recuperación de dos eventos. A continuación [inyecta dos eventos sintéticos](../tests/retencion_loki.py) con antigüedades de 96 h y 1 h, fuerza su escritura y reinicia Loki sobre el mismo directorio. Verifica la eliminación física del bloque de 96 h y la permanencia del reciente, incluso al detener el proceso. Se aceleran la compactación y el retraso de borrado únicamente para esta prueba. El límite temporal de una consulta por sí solo no demostraría la eliminación. En el despliegue habría que mantener persistente el directorio de trabajo del compactor y medir la ocupación durante el ciclo real de 72 h.

Usa alias estáticos y un fichero específico por emisor. En [Explore](https://grafana.com/docs/grafana/latest/visualizations/explore/get-started-with-explore/), una consulta de prueba para el ejemplo de la plantilla es la siguiente.

```logql
{host="nodo",tipo="vm",invitado="servicios",contenedor="proxy",aplicacion="caddy",nivel="error"}
```

El [generador de enlaces](../propuestas/enlace_logs.py) entrega un objeto para la lista `links` del panel. Una vez verificados el acceso privado al origen Loki con UID `homelab-loki` y el alias correspondiente, añade el objeto en la **copia** del panel de ese servicio. Usa `tipo="lxc"` o `tipo="vm"` según el recurso. El enlace abre Explore con el filtro de aplicación y los extremos absolutos `${__from}` y `${__to}`. La prueba unitaria comprueba el JSON, los parámetros decodificados y el rechazo de alias desconocidos. Para probar el salto en un navegador usa el entorno local de [Playwright](pruebas.md) y el mismo binario de Loki.

```bash
LOKI="$(command -v loki)" tests/logs.sh --enlace
```

[El ensayo de navegación](../propuestas/prueba_enlace.cjs) crea un Grafana temporal en un puerto aleatorio de loopback y una instancia de Loki accesible solo desde ese espacio de red. Comprueba el rechazo del acceso anónimo al proxy de Grafana con HTTP 401. Después inicia sesión con una cuenta efímera de laboratorio, pulsa el enlace y exige que se conserve el periodo y aparezca en Explore el evento sintético de la aplicación elegida. Falta comprobar restricciones por organización para usuarios autenticados en el entorno de destino. No hay enlaces activos hacia este piloto. Para revertir, quita los enlaces de la copia, retira la fuente nueva y detén únicamente los servicios añadidos, dejando íntegros sus datos.

## Alertas propuestas sin notificaciones

Las [ocho reglas](../propuestas/alertas.yaml) se evalúan cada minuto. El [ensayo](../propuestas/alertas.test.yaml) usa 32 comprobaciones con datos sintéticos, incluidos recuperación, huecos y duplicados. Para reproducirlo en el clon local, desde `stacks/observabilidad`, usa la versión de Prometheus del Compose.

```bash
image=$(awk '/image: prom\/prometheus/ {print $2}' compose.yaml)
docker run --rm --network none --entrypoint=/bin/promtool \
  -v "$PWD/propuestas:/tests:ro" "$image" check rules /tests/alertas.yaml
docker run --rm --network none --entrypoint=/bin/promtool \
  -v "$PWD/propuestas:/tests:ro" "$image" test rules /tests/alertas.test.yaml
```

| Condición | Política y límites |
| --- | --- |
| Temperatura | El aviso exige 5 min desde el umbral recomendado y por debajo del crítico. El nivel crítico exige 1 min desde el límite crítico. Se usan solo límites publicados por el kernel para CPU global y sensor compuesto de NVMe. Sin los umbrales necesarios no se evalúa la regla correspondiente. |
| Espacio | Raíz y pool `local-lvm` con menos del 5 % libre durante 15 min. Los cocientes requieren capacidad positiva. Revisar la coincidencia del identificador de almacenamiento antes de activar. |
| Recogida | Un destino conocido con `up=0` durante 5 min señala fallo de recogida. La ausencia de una de las cuatro fuentes base durante 5 min señala inventario incompleto. Extiende la lista solo tras verificar cada integración opcional. |
| Energía | Si Node Exporter del host responde pero uno de los dos contadores RAPL está ausente en la ventana de 2 min durante 3 min consecutivos, avisa. Se suprime el aviso de energía cuando ya falla la fuente. |
| Disponibilidad | Una caída confirmada por Kuma durante 3 min produce un único estado por alias. Exige fuente sana y muestras de la fuente y el monitor de hasta 150 s. Sin lectura reciente o en mantenimiento no se deduce una caída. Mantener el envío de avisos de disponibilidad únicamente en Kuma. |

En una fase autorizada, monta el fichero de reglas en Prometheus en lectura y añade su ruta bajo `rule_files` en la configuración privada. Valida con el fichero montado, espera la carga y revisa `/api/v1/rules` junto a `ALERTS{alertstate="firing"}`. El parámetro [for](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/) requiere que la condición siga activa en cada evaluación. La desaparición de una serie puede apagar el aviso sin demostrar recuperación. Estas reglas no comprueban que el propio Prometheus siga vivo, para lo que se conserva la sonda externa. No se configura Alertmanager ni se envían notificaciones. Para volver atrás, restaura la configuración anterior de Prometheus conservando la retención, las fuentes y el volumen.

## Recursos y pruebas de aceptación

| Opción | Coste inicial y criterio para seguir |
| --- | --- |
| Métricas nativas B | Sin proceso adicional de exportación. Empieza por 60 s y ≤100 series nuevas por origen. La alternativa directa de RD Panel propone 9 familias cada 30 s. La instalación actual consulta cada minuto y el agente conserva muestras cada 15 s. Cada 100 series a 60 s generan 144 000 muestras/día, además de las series de scrape. Mide el coste de producir y filtrar antes de añadir histogramas. |
| Exportadores SQL, PostgreSQL, MongoDB, Redis/Valkey | Presupuesto provisional por proceso de 64–128 MiB y 0,1 vCPU media, con scrape cada 60–120 s. Mide también la carga inducida en la base. SQL Exporter usó unos 39,5 MiB de RSS local durante una conexión rechazada. Ese caso devolvió HTTP 500 sin indicadores SQL. En el ensayo con consultas correctas se observaron unos 44 MiB de RSS. Falta medir el consumo sostenido. |
| Lectores API y copias | Para lectores de aplicaciones, reserva inicial de 32–64 MiB por proceso y hasta 5 s de ejecución cada minuto. El adaptador de copias termina tras cada informe. Ajusta frecuencia y límites tras medir. |
| Alloy y Loki | En dos pruebas sintéticas locales, la RSS instantánea osciló entre 217,7 y 222,3 MiB en Alloy y entre 126,6 y 128,8 MiB en Loki. No se midió carga sostenida. Presupuesta por separado al menos 1 GiB de RAM y hasta 1 vCPU para el piloto. A 2 eventos/s y 200 B por evento, 72 h suponen unos 99 MiB brutos por emisor, antes de compresión, índice, WAL y compactación. Reserva un disco independiente y mide un ciclo completo. |

En el equipo de pruebas se validaron ambos trabajos con `promtool`, la plantilla SQL con `sql_exporter -config.check`, cinco pruebas de copias y su exposición con `promtool check metrics`. El piloto local de registros recuperó desde Loki dos eventos válidos y descartó tres líneas inválidas. Quedan pendientes TLS entre equipos, medición durante 72 h de carga real, permisos, integración por origen y ejecución de las DMV. Evalúa cada incorporación con un día de referencia y otro de prueba. Compara RAM, CPU, ocupación, series, duración y errores de recolección. Revierte si el margen libre o el tiempo de respuesta dejan de ser aceptables.
