# Pruebas y estado de la entrega

## Transición de SQL Server y RustDesk

Se probaron cinco rondas en paralelo con 28 series Docker por motor, 15 de SQL y 11 de RD Panel. El [laboratorio](../colectores/envio/README.md#pruebas-locales) verifica las 13 consultas de 08 antes, durante y después del solapamiento con recuentos distintos por origen. Son 78 comprobaciones en el escenario normal y otras 78 con caída. A los 151 s sin renovación se ocultan las lecturas. Se revisó 08 con Playwright a 1366, 1920, 2560 y 390 px. Se reprodujo el cambio en privado con los agregados reales a 1366 px y se comprobaron las 13 consultas en producción a ambos lados del corte. Las 25 consultas SQL mantuvieron los valores y las ausencias previstas cuando no hubo operaciones.

## Piloto de envío y DNS

El 19 de diciembre se compararon diez pares de lecturas de Docker de Authentik. Las 54 series conservaron sus etiquetas y coincidieron los 29 valores de inventario, salud y límites. Las lecturas estaban separadas entre 38 y 41 segundos. La tasa agregada de CPU fue de 0,0380 y 0,0377 vCPU. La escritura difirió en torno al 2 %. La lectura de disco permaneció a cero en ambas fuentes. Tras el cambio, los acumulados conservaron su continuidad y se volvieron a contrastar los paneles de E/S de 04, 04b y 04c en los cinco motores.

El [laboratorio DNS](../colectores/envio/README.md#pruebas-locales) ejecutó 45 consultas por escenario con lecturas válidas, fallidas y caducadas. Se verificaron 06 y 06b con Playwright a 1366, 1920, 2560 y 390 px. El complemento Prometheus devolvió un 404 conocido para su traducción al español. Se revisó además 06b a 1366 px con agregados reales en una reproducción privada. Las 15 consultas de 06b devolvieron datos en producción y se contrastaron los 16 UID y sus definiciones. No se reiniciaron las aplicaciones ni se modificó el servicio DNS.

## Disco de Docker en los LXC

El 16 de diciembre de 2026, antes del despliegue, se contrastaron dos rondas de estadísticas de Docker con los contadores por dispositivo de los nueve contenedores activos de los LXC. Las pruebas de `python3 -B colectores/test_colectores.py -v` simulan LVM sobre una partición, capas con cifras distintas, topología incompleta, ausencia de la fila física y dos discos.

Tras actualizar los [dos lectores](../colectores/local.md#disco-por-contenedor), se evaluaron en Prometheus las consultas de disco de los JSON desplegados en un mismo instante. Se compararon ambas tasas en 04 para 29 contenedores, en 04b para los cuatro proyectos de los LXC y en 04c para cada una de sus nueve réplicas activas. Coincidieron por motor, proyecto y servicio. Las seis fuentes siguieron disponibles. El canal `docker-local` pasó de 175 a 193 muestras de un máximo de 256, sin errores de lectura. Las 18 series nuevas a 60 s representan entre 2,2 y 4,5 MiB en 90 días a 1–2 bytes por muestra, antes de índices y WAL.

## Unidades de red y tráfico de invitados

El 15 de diciembre de 2026 se publicaron los cambios de red en 02, 03, 03b, 04, 04b, 04c y 06. Se validaron las 14 vistas cargadas y el contenido de los archivos sin reiniciar servicios. En 06, las dos gráficas usan el mismo conjunto de ocho invitados y el estado de las interfaces ocupa todo el ancho. Para repetir la comprobación ejecuta `CENTRO_DOCKER=1 KUMA=1 bash tests/laboratorio.sh python3 -B tests/red.py` desde el directorio de observabilidad. La prueba contrasta las tasas de cada invitado con ambos contadores de Proxmox y comprueba la disposición de 06. Verifica además la conversión de bytes a bits en las vistas de red y que el disco siga en bytes por segundo. Antes y después de la recarga se cotejó cada tasa modificada con la lectura en bytes multiplicada por ocho en el mismo instante.

## Resultados

| Comprobación | Resultado |
| --- | --- |
| Referencia y estructura | 30 ID originales conservados, incluidas las 14 expresiones de energía. Se verifican UID, variables anteriores, fuente, enlaces internos, separación de opcionales y solapamientos en 24 columnas. [Matriz completa](matriz.md). |
| Prometheus antes de los tres lectores | Nueve JSON con consultas, incluidos Disponibilidad y el Resumen ampliado. Se evaluaron 205 destinos de panel y 443 peticiones distintas sin errores. Se repitieron 93 consultas de Kuma correctamente tras recibir dos muestras. Las predicciones 13 y 14 de Almacenamiento quedaron vacías porque no se cumplían las condiciones para extrapolar. |
| Laboratorio | Grafana 13.3.2 y Prometheus 3.16.0. El lote de las 15 plantillas JSON de Git evaluó 303 destinos y 577 peticiones distintas sin errores. Se comprobó aparte el Resumen generado. La muestra normal contiene ocho días de RAPL, por lo que a 14 días faltan los totales protegidos por cobertura. |
| Energía | [348 pares en 13 escenarios](energia.md), 301 resultados idénticos y 47 ausencias coincidentes. Quince comprobaciones adicionales de cobertura, límites y temperaturas. Se aceptó el 95 % exacto y se rechazó una muestra menos. |
| Archivo energético | [Restauración aislada](archivo.md) de los contadores privados y comparación del cierre diario con PromQL. El ensayo sintético de 1 830 fechas comprueba exportación, restauración y regeneración sin detalle. El escenario visual independiente usa 1 827 fechas, con huecos y tarifa desconocida. Se abrieron las filas plegadas del archivo. |
| Temperaturas y RAM | La consulta real conservó el pico de 85 °C de CPU global y núcleo 3 en ventanas de 6 h, 7 d y 30 d. El último rango solo tenía datos parciales. Se repitió el caso con [serie sintética y pasos fijos](energia.md). Playwright mostró 44,4 MiB de 512,0 MiB. Se comprobó la comparativa global con doce invitados simulados. |
| Aprovisionamiento | La prueba local compara la fuente, UID, títulos, ID de panel y marca de aprovisionamiento por API. Las ocho plantillas base y las siete adicionales se verifican separadamente de los JSON generados. El Archivo energético desplegado es una vista privada sin consultas PromQL. |
| Playwright | [Galería por resolución](galeria.md) con capturas sintéticas a 1366, 1920, 2560 y 390 px de ancho. Segunda revisión de las diez vistas iniciales a 1366 × 768 en el laboratorio privado con un corte real anonimizado de 20 minutos, visualizando los últimos 15. Primer panel entre 1,10 y 1,73 s en ese equipo. Las comparativas largas sin datos se comprobaron por separado. Sin recortes de títulos ni errores de consulta. No se publican las imágenes de ese ensayo. |
| Navegación | Clic en dos nombres de Proxmox, uno LXC y otro VM, y en una barra Docker. Se comprobaron UID, rango, servidor y contenedor, grupo, selección múltiple, tarifa, margen, URL de Hoy y apertura de Explorar. Los enlaces entre Resumen y Disponibilidad conservaron el intervalo. Una franja de estado abrió el servicio seleccionado. |
| Kuma | Se comprobó el filtro con dos destinos para el mismo identificador. Se evaluaron dos cronologías de 18 sondas y 361 puntos por sonda, sin duplicados. Las pruebas diferencian cuatro estados de Kuma, error de recogida y ausencia de muestra. La disponibilidad en Grafana comienza con la integración. |
| Lectores activos | [RD Panel, Docker en Debian y cuatro LXC y SMART](../colectores/README.md). Tras la [separación de Debian y Docker](fase-docker.md), los 14 UID y las definiciones de Grafana coinciden con los ficheros desplegados. Se verificaron los seis destinos y el canal privado de Docker. |
| Fuentes opcionales | [SQL Server](integraciones.md#c--sql-server-2025) con 14 métricas en Developer, ensayo reversible y activación verificada a través del canal privado. [Entradas de aplicaciones](aplicaciones.md) probadas con motores locales de PostgreSQL, MongoDB, Redis, Valkey, Caddy y Navidrome. Queda por medir la carga continuada y comprobar los permisos de las aplicaciones. |
| Alertas y registros | Ocho reglas y 32 evaluaciones de promtool. El [piloto de Loki y Alloy](integraciones.md) verificó el enlace a Explore, el filtro y la retención de 72 h con compactación acelerada. Se eliminó físicamente el bloque de 96 h y se conservó el de 1 h. No se enviaron notificaciones. |

El lote real reutiliza expresiones idénticas. Cada consulta GET distinta tiene un límite de 5 s y se deja una pausa de 90 ms. Se evaluaron 15 min, 1 h, 6 h, 24 h, 7 y 14 días. Para 6 h se usó `query_range` en series con paso de cinco minutos y siete puntos diarios más el extremo inicial en el gráfico diario. Para el resto se comprobó el punto final interpolando el rango y los pasos. La prueba del pico térmico usa otras ventanas y pasos. Todas las incidencias se simularon fuera del homelab.

### Iteraciones y límites visuales

1. La primera consulta al laboratorio detectó que el servidor leía una TSDB vacía. Se fijó la ruta de los bloques importados. Una primera simulación de reloj alteraba la API de rendimiento del navegador. Se sustituyó por una fecha fija sin modificar esa API.
2. El selector de servidor escapaba los puntos como expresión regular. Se verificó el error HTTP 400 y se pasó a coincidencia literal en ese selector de valor único. La tabla enlaza por nombre y los rankings transmiten servidor y nombre.
3. En móvil se acortaron encabezados y el título diario que competía con el rango de siete días. Los nombres de los rankings con enlace van sobre la barra. Se fijó el origen visual de las barras diarias a cero y se revisó el contraste del cian en claro. La tabla móvil requiere desplazamiento horizontal y una interrupción muy breve puede no admitir su texto completo en la franja. Usa el tooltip o amplía la ventana.
4. En la cronología de Kuma, una lectura en el extremo inicial puede quedar fuera de la consulta de rango. Se recupera también el catálogo observado en `@ start()` para conservar una franja gris por servicio cuando la recogida falla justo después. Si falta toda la selección se usa una sola franja gris. El panel de porcentajes y la tabla requieren desplazamiento con 18 sondas.
5. La imagen oficial devuelve **HTTP 404** para `/public/plugins/prometheus/locales/es-ES/prometheus.json` también en los originales. Queda registrado junto con el mensaje de recurso de Chromium. El script tolera solo ese caso conocido. Las consultas y las visualizaciones funcionan. Grafana puede conservar textos internos en inglés. No se alteró la imagen. Se comprobó el [tema claro](capturas/resumen-claro.png) en Resumen, Energía y Debian, y el oscuro en todas las vistas. Móvil es una emulación de Chromium de 390 × 844, sin pruebas en otros motores ni teléfono físico.

[Alta presión de recursos](capturas/resumen-carga.png) · [Fallo de cAdvisor](capturas/resumen-caida.png) · [Monitor de Kuma caído](capturas/kuma-caida.png) · [Error al leer Kuma](capturas/kuma-fuente.png) · [Rango con cobertura insuficiente](capturas/energia-insuficiente.png) · [Detalle térmico](capturas/energia-sensores.png)

Las verificaciones de escenarios cubren funcionamiento normal, CPU y RAM altas, raíz y pool casi llenos, temperatura crítica, bloqueo SQL, caída de un invitado, monitor, relay y exportador, desaparición de muestras, ausencia de DRAM y arranque con poco histórico. La recreación de contenedor se simula cambiando la identidad de la serie y reiniciando el contador. Esto verifica el cálculo de tasas y la agrupación posterior. No proporciona un recuento real de reinicios. Los escenarios sintéticos no evalúan la carga de operación sostenida.

## Repetir en local

Desde `stacks/observabilidad` en un equipo de pruebas con Docker local, Compose, Bash, curl, OpenSSL, Git, Python 3.11+ con SQLite, Node.js 20+ y Gitleaks. Conserva acceso a la referencia de la matriz. Los scripts de Compose toman valores del ejemplo. El laboratorio no ejecuta el Compose del homelab. Usa una red nueva, contenedores temporales, almacenamiento desechable y puerto aleatorio de Grafana solo en loopback. La fuente y el proveedor se montan en lectura. Usa muestras sintéticas al generar capturas para Git. Cualquier ensayo con series reales requiere autorización, una carpeta de salida separada y revisión privada. Los comandos siguientes usan solo datos de prueba.

La [prueba de privacidad](../tests/privacidad.sh) aplica Gitleaks al historial disponible y al árbol publicable. Además revisa direcciones IPv4, correos y enlaces locales. Revisa manualmente dominios, etiquetas, imágenes, nombres y los archivos nuevos antes de compartir el repositorio. Las ramas remotas sin descargar y los archivos ignorados no forman parte del análisis.

```bash
docker pull "$(awk '/image: prom\/prometheus:/ {print $2}' compose.yaml)"
python3 -B tests/inventario.py
tests/config.sh
tests/kuma.sh
python3 -B colectores/test_colectores.py -v
python3 -B tests/paneles.py
ARCHIVO_PROMQL=1 python3 -B tests/test_archivo.py -v
python3 -B tests/energia.py
tests/privacidad.sh
tests/laboratorio.sh bash -ec 'python3 -B tests/provisioning.py; python3 -B tests/consultas.py'
OPCIONALES=1 tests/laboratorio.sh bash -ec 'python3 -B tests/provisioning.py; python3 -B tests/consultas.py --opcionales'
for escenario in normal carga caida hueco reinicio sin-dram corto; do
  ESCENARIO="$escenario" OPCIONALES=1 tests/laboratorio.sh python3 -B tests/escenarios.py || break
done
```

El [ensayo de aplicaciones](aplicaciones.md) instala la dependencia de análisis de métricas en un entorno temporal y ejecuta `tests/servicios.sh`. Para registros, sigue los [pasos de Loki y Alloy](integraciones.md) con los binarios verificados, incluida la prueba `tests/logs.sh --enlace` con Playwright. El ensayo de retención comprueba persistencia y eliminación física. Falta medir un ciclo de 72 h con la carga de destino.

Para regenerar las capturas en una carpeta nueva y ejecutar las interacciones usa el bloque siguiente. Para revisar el laboratorio manualmente, ejecuta `OPCIONALES=1 tests/laboratorio.sh` y selecciona las seis horas anteriores al instante final de las muestras, 13 de diciembre de 2026 a las 18:00 UTC. El navegador automatizado fija ese instante. Pulsa Intro al terminar. El script elimina solo los contenedores y la red que ha creado y su carpeta temporal. Las imágenes descargadas pueden permanecer en la caché del equipo que repita la prueba.

```bash
(
  set -euo pipefail
  deps=$(mktemp -d)
  trap 'rm -rf -- "$deps"' EXIT
  export PLAYWRIGHT_BROWSERS_PATH="$deps/navegadores"
  npm install --prefix "$deps" --no-audit --no-fund playwright@1.58.2
  "$deps/node_modules/.bin/playwright" install chromium
  export NODE_PATH="$deps/node_modules" OPCIONALES=1 ANTES=1
  export OUT="$(mktemp -d)"
  echo "Capturas de revisión en $OUT"
  tests/laboratorio.sh bash -ec '
    python3 -B tests/provisioning.py
    python3 -B tests/consultas.py --opcionales
    node tests/navegacion.cjs
    node tests/visual.cjs
    THEME=light OUT="$OUT/claro" W=1366 node tests/visual.cjs homelab-energia homelab-resumen homelab-debian
  '
  KUMA=1 HISTORICO=1 ANTES=0 OUT="$OUT/ampliado" tests/laboratorio.sh bash -ec '
    python3 -B tests/kuma_panel.py
    mkdir -p "$OUT/interiores"
    EXTRA="$OUT/interiores" node tests/visual.cjs homelab-kuma homelab-resumen homelab-historico
    OUT="$OUT/estados" node tests/kuma.cjs
  '
)
```

La segunda ejecución sustituye la plantilla de Resumen por una copia ampliada con las 18 sondas simuladas. El [ensayo de Kuma](../tests/kuma_panel.py) usa las consultas leídas de Grafana. El [ensayo de navegador](../tests/kuma.cjs) prueba enlaces, RAM, selección y estados. Para reproducir la captura de Resumen con el bloque de Kuma centrado, ajusta el desplazamiento hasta que se vea el encabezado de la fila. En Archivo energético abre una fila de año y comprueba una fecha con cobertura insuficiente. La captura automática inicial deja las filas plegadas.

En la revisión original se usó Playwright 1.58.2 con Chrome for Testing 156.0.8078.4 disponible localmente mediante `CHROME`. Para comparar píxeles usa el mismo navegador y fuentes. La galería conserva las PNG sin datos de producción. Define `EXTRA` como directorio existente para guardar encuadres interiores, `W=390` para un solo ancho y `FROM=now-14d` para probar cobertura. `ESCENARIO=carga` y `ESCENARIO=caida` reproducen las otras capturas de diagnóstico.

## Consultas de lectura en una revisión posterior

Desde el **equipo de administración**, con autorización para el entorno real, genera el lote de las nueve vistas activas con PromQL desde una copia aislada de las plantillas. No ejecutes expresiones de una revisión que no hayas inspeccionado. En el **LXC de observabilidad** el modo `--stdin` usa solo el Prometheus de loopback y devuelve recuentos, sin etiquetas. No repitas el lote si la instancia está bajo presión.

```bash
(
  set -euo pipefail
  umask 077
  lote=$(mktemp -d)
  trap 'rm -rf -- "$lote"' EXIT
  mkdir -p "$lote/tests" "$lote/grafana/dashboards"
  cp tests/consultas.py "$lote/tests/"
  cp grafana/dashboards/{resumen,hosts,invitado,debian,contenedor,energia,red,discos}.json "$lote/grafana/dashboards/"
  python3 -B propuestas/activar_kuma.py --salida "$lote/grafana/dashboards"
  python3 -B "$lote/tests/consultas.py" --exportar > "${LOTE_PRIVADO:?Ruta privada para el lote}"
)
```

Una vez disponible el lote en una ruta privada del LXC y el script en el clon aprobado, ejecuta desde el stack del **LXC**.

```bash
python3 -B tests/consultas.py --stdin < "${LOTE_PRIVADO:?Ruta del lote en el LXC}"
```

### Colectores y diferencias con el laboratorio

La consulta directa de solo lectura al motor Debian confirmó 22 contenedores de seis proyectos, 20 activos y dos finalizados en ese momento. Los 22 tenían una correspondencia única de proyecto, servicio y réplica. El lector produjo 285 series previstas en memoria, incluidas las de estado de la recogida. Se observó E/S para 20 contenedores y tráfico atribuible en 19. Se evitaron doble conteo y publicación del catálogo. La comprobación de SMART devolvió los siete campos previstos, además de los dos indicadores de recogida que añade el lector. Los otros cuatro motores están en LXC independientes. No se ha habilitado acceso remoto a sus sockets.

En la variante de RD Panel para textfile, la consulta local devolvió nueve valores agregados sin etiquetas en menos de un segundo. Se probaron tres condiciones en Prometheus aislado, lectura válida, fallo y antigüedad de 151 s. Consulta las [capturas, límites y procedimiento de la variante local](../colectores/README.md#rd-panel-mediante-el-agente-de-proxmox). No se cambia el cortafuegos de la interfaz administrativa.

### Comprobación tras el alta

- Tras incorporar el lector Docker de SQL Server se contrastaron 105 consultas de 04b en los cinco motores. Entre 35 contenedores hay 34 réplicas identificadas y una [reserva detenida](../colectores/local.md#comprobación-de-una-reserva-detenida). Se comprobaron las estadísticas de los 29 activos. La reproducción local usó las 462 series de Docker y la plantilla activa verificada por SHA-256. El contraste de caducidad descuenta la edad inicial de cada lectura para probar exactamente los segundos 179 y 180. La revisión visual en Grafana local cubrió 390, 1366, 1920 y 2560 píxeles. Al seleccionar el quinto motor cambiaron también el proyecto y el servicio. Se contrastaron CPU y tráfico de red con los incrementos de los contadores en una ventana completa de cinco minutos. Persistió el 404 de traducción conocido.
- En la ampliación anterior del [canal privado](../colectores/local.md), se comprobaron las 21 consultas de 04b en cada uno de los cuatro motores reales. Se cotejaron 33 réplicas y 28 lecturas de uso. Se reprodujeron las 436 series de Docker en un Grafana aislado con la misma plantilla. Playwright cubrió los dos motores nuevos a 390, 1366, 1920 y 2560 píxeles y el proyecto detenido a 1366. No hubo errores de consulta ni títulos truncados. Se mantuvo el 404 de traducción conocido. Las capturas con datos reales quedan fuera de Git.
- En la primera entrega se ejecutaron 45 consultas de las tres vistas en Prometheus real. Respondieron las 13 de RustDesk, las 11 de SMART y 19 de las 21 de Docker para la réplica elegida. Faltaban exclusivamente las dos cuotas que el motor no tenía configuradas en esa réplica. Se comprobaron además estado, sonda y disponibilidad de estadísticas para todas las réplicas.
- Se revisaron las tres vistas a cuatro resoluciones con datos sintéticos. Se repitió la revisión de Docker tras separar «Sin actividad» de «Sin sonda». El ensayo privado a 1366 × 768 se hizo en el laboratorio con series reales anonimizadas desde el alta, en ventanas de 15 minutos. Incluyó las dos variantes de cuotas y una réplica finalizada. El primer panel apareció entre 1,68 y 2,10 s. Las curvas solo cubren el tiempo de recogida. No se hallaron recortes ni errores de consulta. Persistió el 404 de traducción ya descrito.
- El laboratorio reprodujo las trece vistas con los generadores del Resumen, archivo y RD Panel. Se compararon el orden, los ID, los títulos y las expresiones de panel frente a la API de Grafana. Las 45 consultas de los lectores devolvieron datos en el escenario normal. Se comprobaron 90 casos en los límites de caducidad de 150, 180 y 2100 s. El reloj de la expresión se adelantó sin sacar las muestras de la ventana de consulta.

### Aceptación de cada lector

En el **equipo de pruebas**, desde el stack y con Playwright y Chromium configurados como se indica arriba, ejecuta el escenario sintético normal. Se genera la variante de RustDesk para Node Exporter. La prueba de navegador recorre tres combinaciones de motor, proyecto y servicio y comprueba la consulta de estado que sale de Grafana y los valores que aparecen en la interfaz.

```bash
KUMA=1 HISTORICO=1 RDPANEL=1 LECTORES=1 tests/laboratorio.sh bash -ec '
  python3 -B tests/provisioning.py
  for vista in rustdesk motores nvme; do python3 -B tests/pilotos.py "$vista"; done
  python3 -B tests/rdpanel.py
  node tests/pilotos.cjs
'
```

Para comprobar una fuente ya instalada, espera dos lecturas del agente y dos rondas del lector antes de interpretar las tasas. En el **LXC de observabilidad** con el clon revisado, desde el stack, elige solo la vista en alta. El siguiente ejemplo usa `rustdesk`. Para los otros pilotos usa `motores` o `nvme`.

```bash
set -o pipefail
vista=rustdesk
python3 -B tests/pilotos.py "$vista" --exportar | python3 -B tests/pilotos.py "$vista" --stdin
```

El segundo proceso evalúa exclusivamente el lote de confianza recibido por la entrada estándar contra Prometheus en loopback. Fija un instante común, valida antigüedad, lectura de textfile, etiquetas y valores finitos. Rechaza series duplicadas en los indicadores individuales. Contrasta los recuentos de Docker y comprueba el detalle de una réplica activa. Solo admite ausencias justificadas por las series de límites, red o disco. El alta inicial exige un catálogo completo y sondeos correctos. Un fallo obliga a comprobar la fuente antes de publicar la vista. Estos controles puntuales complementan el contraste directo con cada servicio y la inspección visual.

## Pendiente en producción

- Comprobar el aspecto tras el proxy con los perfiles habituales, la zona temporal al navegar y el coste de varias pestañas concurrentes.
- Confirmar el siguiente cierre UTC, la procedencia de las tarifas y el crecimiento de bloques. Vigilar el margen de los 90 días tras incorporar cada fuente.
- Autorizar y probar [una integración cada vez](despliegue.md). Revisar alcance, acceso mínimo, cardinalidad y consumo real antes de habilitar sus paneles.
- Validar restricciones de acceso a Loki, retención y datos descartados en el entorno de destino. Las reglas y los canales de aviso requieren activación explícita.

## SQL Server mediante el canal privado

El ensayo de alta, lectura y retirada en la misma imagen Developer rechazó una retirada con identidad ajena. En producción, tres marcas consecutivas distintas con 14 indicadores y sin etiquetas de aplicación, seis destinos sanos y cero errores de textfile. El canal pasó de 160 a 175 muestras de 256. Se verificaron los 15 UID y las 25 consultas de 10. Cuando la tasa de operaciones fue cero, las dos esperas medias quedaron vacías. La vista se renderizó en cuatro anchos con datos sintéticos.

```bash
python3 -B tests/test_sql_canal.py
SQL_LOCAL=1 OPCIONALES=1 ESCENARIO=caida bash tests/laboratorio.sh python3 -B tests/sql_estados.py
SQL_LOCAL=1 OPCIONALES=1 KUMA=1 bash tests/laboratorio.sh node tests/visual.cjs homelab-sql
```

El [ensayo de motor](integraciones.md#c--sql-server-2025) utiliza datos ficticios. El escenario de caída comprueba también una marca antigua con valores aún presentes.
